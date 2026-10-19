"""
Benchmark PhishZoo OPTIMISE (env conda: env_phishzoo).

Meme algorithme que l'original (SIFT + FLANN knnMatch, ratio de Lowe 0.9,
matchRatio = matchNum*100/nb_kp_logo, max sur les logos des marques candidates,
meme pre-filtre textuel TF-IDF). On supprime TROIS recalculs redondants
presents dans la boucle d'origine :

  1. les descripteurs SIFT des LOGOS de la targetlist sont calcules UNE FOIS
     (cache disque .npz par marque) au lieu d'une fois par capture ;
  2. les descripteurs SIFT de la CAPTURE sont calcules UNE FOIS par capture
     au lieu d'une fois par marque comparee (l'original refait imread +
     detectAndCompute a chaque marque -> jusqu'a 277x la meme image) ;
  3. l'index FLANN sur les descripteurs de la CAPTURE est construit UNE FOIS
     par capture (add/train) au lieu d'une fois par logo compare : l'original
     appelle knnMatch(logo_des, des_scr) ~1300 fois par capture, ce qui
     reconstruit ~1300 fois le meme KD-tree. Verifie identique a 1e-6 pres.

Gain principal sur le cas SANS HTML (comparaison a toutes les marques), ou
l'original atteint ~600 s/capture.

CORRECTION DE NORMALISATION (-min_logo_kp / -min_match_kp)
----------------------------------------------------------
matchRatio est une FRACTION dont le denominateur est le nombre de descripteurs
du logo de reference (eval_phishzoo.py:204). La targetlist expand277 contient
des logos minuscules ou quasi uniformes : `Luno||7.png` n'a qu'UN descripteur
SIFT, `Apple||4.png` en a deux. Un seul appariement fortuit y produit donc un
matchRatio de 100, tres au-dessus du seuil de 40 -> n'importe quelle page est
declaree phishing. Mesure sur benign_v2 (200 pages legitimes) : 100% de faux
positifs, dont 107 attribues a "Luno", et une AUC de 0.31 (pire que le hasard,
signature d'un score anti-correle).

Le denominateur n'est toutefois PAS la cause principale : meme en n'gardant que
des logos de plus de 100 descripteurs, un logo Apple obtient 89 appariements sur
112 contre une capture Amazon sans rapport. La cause dominante est le ratio du
test de Lowe fixe a 0.9 dans l'original (eval_phishzoo.py:203), tres au-dela du
0.8 recommande par Lowe : a 0.9 le test n'ecarte quasiment aucun appariement
aleatoire, et le maximum pris sur ~1300 logos candidats est alors du bruit.

Trois garde-fous, actifs par defaut :
  -min_logo_kp N   ignore les logos de reference ayant < N descripteurs, pour
                   lesquels la fraction n'a aucune signification statistique
                   (N=20 retire 2.7% des logos et AUCUNE marque ne perd tous
                   les siens : les 277 marques restent couvertes) ;
  -min_match_kp M  exige au moins M keypoints apparies en valeur ABSOLUE, la
                   fraction seule ne suffisant pas (M=4, seuil usuel de Lowe
                   pour une reconnaissance d'objet fiable) ;
  -lowe_ratio R    R=0.8 (recommandation de Lowe) au lieu de 0.9.

  -min_logo_kp=0 -min_match_kp=0 -lowe_ratio=0.9 reproduit EXACTEMENT le
comportement publie, a utiliser pour la ligne "as published" du papier.

ECART ASSUME AVEC L'ORIGINAL : cas SANS HTML
--------------------------------------------
L'original appelle toujours `TokenSite(html_content, url)`, meme quand
html_content vaut "" : le pre-filtre se rabat alors sur les seuls tokens de
l'URL. La couche benchmark, elle, compare a TOUTES les marques quand le HTML
manque (choix present aussi dans bench_phishzoo.py, anterieur a ce script).
Raison : les captures generees par IA portent un domaine factice
(`ai-generated-site.local`) qui ne produit aucun token, donc le filtre d'origine
ne retiendrait aucune marque candidate et PhishZoo ne pourrait JAMAIS les
flaguer — le benchmark n'aurait plus de sens sur ces echantillons.
Ce chemin est plus permissif que l'original (maximum pris sur plus de marques).
Sur data/bench_full il ne concerne que 15 echantillons sur 696, tous du groupe
real_phish. A signaler en publication.

Option -max_side : sous-echantillonne la capture avant SIFT (accelere fortement
sur les captures pleine page). PAR DEFAUT DESACTIVE (0) pour rester strictement
identique a l'original ; l'activer (>0) modifie legerement les scores.

Option -dump_matches : ecrit un CSV de diagnostic (un logo par ligne) permettant
de rejouer hors-ligne n'importe quel couple (min_logo_kp, min_match_kp) sans
relancer le matching.

Usage :
  conda run -n env_phishzoo python bench_phishzoo_fast.py \
      -input_csv=... -input_folder=... -output_csv=... [-max_side=0]
  # reproduction du comportement publie :
  ... -min_logo_kp=0 -min_match_kp=0
"""
import os
import sys
import time
import argparse
import numpy as np
import pandas as pd
import cv2 as cv

from eval_phishzoo import TokenSite, get_content, dict_construct

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "benchmark"))
from confidence import StdWriter, write_meta, phishing_conf, clip01  # noqa: E402

TECHNIQUE = "phishzoo"
LOGO_EXTS = ("png", "jpg", "jpeg", "PNG", "JPG", "JPEG")


def list_brand_folders(targetlist):
    return [b for b in os.listdir(targetlist)
            if (not b.startswith(".")) and (not b.endswith((".txt", ".npy", ".pkl")))]


def _sift():
    # meme extracteur que l'original
    return cv.xfeatures2d.SIFT_create()


def build_logo_cache(targetlist, brands, cache_path):
    """Descripteurs SIFT de tous les logos de la targetlist, calcules UNE fois.
    Cache disque .npz : cle '<brand>||<logo_file>' -> descripteurs (Nkp x 128).
    Les logos loginpage/homepage sont exclus (comme logo_kp() d'origine)."""
    if os.path.exists(cache_path):
        data = np.load(cache_path, allow_pickle=True)
        cache = {k: data[k] for k in data.files}
        print(f"[{TECHNIQUE}] cache logos charge ({len(cache)} logos) depuis {cache_path}")
        return cache
    print(f"[{TECHNIQUE}] construction du cache SIFT des logos (une seule fois)...")
    sift = _sift()
    cache = {}
    t0 = time.time()
    for b in brands:
        bdir = os.path.join(targetlist, b)
        if not os.path.isdir(bdir):
            continue
        for f in os.listdir(bdir):
            if f.startswith(("loginpage", "homepage")) or not f.endswith(LOGO_EXTS):
                continue
            img = cv.imread(os.path.join(bdir, f), cv.IMREAD_GRAYSCALE)
            if img is None:
                continue
            _, des = sift.detectAndCompute(img, None)
            if des is None or len(des) == 0:
                continue
            cache[f"{b}||{f}"] = des.astype(np.float32)
    np.savez_compressed(cache_path, **cache)
    print(f"[{TECHNIQUE}] cache logos construit ({len(cache)} logos) en {time.time()-t0:.1f}s -> {cache_path}")
    return cache


def brand_of(key):
    return key.split("||", 1)[0]


def is_original(args):
    """Vrai si les trois garde-fous sont desactives -> comportement publie."""
    return (args.min_logo_kp == 0 and args.min_match_kp == 0
            and abs(args.lowe_ratio - 0.9) < 1e-9)


def screenshot_des(path, max_side, sift, flann_dummy=None):
    """Descripteurs SIFT de la capture, calcules UNE fois. max_side>0 -> resize."""
    img = cv.imread(path, cv.IMREAD_GRAYSCALE)
    if img is None:
        return None
    if max_side and max(img.shape[:2]) > max_side:
        s = max_side / max(img.shape[:2])
        img = cv.resize(img, (int(img.shape[1]*s), int(img.shape[0]*s)),
                        interpolation=cv.INTER_AREA)
    _, des = sift.detectAndCompute(img, None)
    return des


def match_counts(des_scr, cand, ratios, chunk=50000):
    """Nombre de keypoints apparies pour chaque logo candidat, pour PLUSIEURS
    ratios de Lowe a la fois.

    cand = [(brand, logo_file, des), ...] -> matrice (len(cand), len(ratios)).
    Empile tous les descripteurs de logos en UNE matrice de requete et interroge
    un index FLANN construit une seule fois sur des_scr : mathematiquement
    identique a un knnMatch(logo_des, des_scr) par logo (le voisinage d'un
    descripteur de requete ne depend pas des autres requetes), mais sans
    reconstruire le KD-tree a chaque logo.

    Les ratios sont evalues sur les MEMES appariements (le cout est dans le
    knnMatch), ce qui permet de balayer le parametre en une seule passe.
    """
    if not cand:
        return np.zeros((0, len(ratios)), dtype=int)
    sizes = np.array([len(d) for _, _, d in cand])
    owner = np.repeat(np.arange(len(cand)), sizes)
    Q = np.vstack([d for _, _, d in cand]).astype(np.float32)

    flann = cv.FlannBasedMatcher(dict(algorithm=0, trees=5), dict(checks=50))
    flann.add([np.asarray(des_scr, dtype=np.float32)])
    flann.train()

    # d0/d1 par descripteur de logo ; inf = jamais compte comme appariement.
    # Fidelite a getMatchNum() : le test d'origine est `d0 < ratio * d1`, donc
    # quand d1 == 0 il est FAUX (d0 >= 0). Mettre rel a 0 dans ce cas compterait
    # un appariement que l'original rejette -> on laisse inf.
    rel = np.full(len(Q), np.inf, dtype=np.float32)
    for start in range(0, len(Q), chunk):
        for i, mn in enumerate(flann.knnMatch(Q[start:start + chunk], k=2)):
            if len(mn) == 2 and mn[1].distance > 0:
                rel[start + i] = mn[0].distance / mn[1].distance
    out = np.zeros((len(cand), len(ratios)), dtype=int)
    for j, r in enumerate(ratios):
        # meme test que getMatchNum(matches, r) : m.distance < r * n.distance
        out[:, j] = np.bincount(owner[rel < r], minlength=len(cand))
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("-input_csv", required=True)
    parser.add_argument("-input_folder", required=True)
    parser.add_argument("-output_csv", required=True)
    parser.add_argument("-targetlist", default="../../data/targetlist/expand277")
    parser.add_argument("-domain_path", default="domain_map.pkl")
    parser.add_argument("-threshold", type=float, default=40.0)
    parser.add_argument("-conf_scale", type=float, default=10.0)
    parser.add_argument("-recompute_tfidf", action="store_true")
    parser.add_argument("-recompute_logocache", action="store_true")
    parser.add_argument("-max_side", type=int, default=0,
                        help="0 = identique a l'original ; >0 = resize capture (plus rapide, scores approx.)")
    parser.add_argument("-min_logo_kp", type=int, default=20,
                        help="ignore les logos de reference ayant moins de N descripteurs SIFT "
                             "(denominateur trop petit -> matchRatio non significatif). 0 = original.")
    parser.add_argument("-min_match_kp", type=int, default=4,
                        help="nombre ABSOLU minimum de keypoints apparies pour qu'un logo compte. "
                             "0 = original.")
    parser.add_argument("-lowe_ratio", type=float, default=0.8,
                        help="ratio du test de Lowe. 0.9 = valeur de l'original (bien "
                             "au-dela du 0.8 recommande : n'ecarte quasiment aucun "
                             "appariement aleatoire)")
    parser.add_argument("-dump_matches", default="",
                        help="CSV de diagnostic (un logo candidat par ligne, comptes a "
                             "plusieurs ratios de Lowe) pour rejouer les seuils hors-ligne")
    args = parser.parse_args()

    # le ratio demande est toujours evalue ; les autres servent au balayage
    SWEEP = sorted({0.7, 0.75, 0.8, 0.85, 0.9, args.lowe_ratio})
    RI = SWEEP.index(args.lowe_ratio)

    setup_start = time.time()
    brands = list_brand_folders(args.targetlist)

    # TF-IDF (pre-filtre textuel) — identique a l'original
    n_tfidf = sum(os.path.exists(os.path.join(args.targetlist, b, "tfidf.csv")) for b in brands)
    if args.recompute_tfidf or n_tfidf < len(brands) // 2:
        print(f"[{TECHNIQUE}] construction des tokens TF-IDF...")
        dict_construct(args.targetlist, args.domain_path)
    else:
        print(f"[{TECHNIQUE}] tokens TF-IDF en cache ({n_tfidf} marques)")
    ground_token_dict = {}
    for b in brands:
        try:
            tok = pd.read_csv(os.path.join(args.targetlist, b, "tfidf.csv"))
            ground_token_dict[b] = [str(c).lower() for c in tok.iloc[:, 0]]
        except Exception:
            ground_token_dict[b] = []

    # cache SIFT des logos (le gros gain)
    tag = os.path.basename(args.targetlist.rstrip("/"))
    cache_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                              f"cache_{tag}_sift_logos.npz")
    if args.recompute_logocache and os.path.exists(cache_path):
        os.remove(cache_path)
    logo_cache = build_logo_cache(args.targetlist, brands, cache_path)
    # index par marque -> liste de (logo_file, des), logos trop pauvres ecartes
    by_brand = {}
    n_dropped = 0
    for key, des in logo_cache.items():
        if args.min_logo_kp and len(des) < args.min_logo_kp:
            n_dropped += 1
            continue
        by_brand.setdefault(brand_of(key), []).append((key.split("||", 1)[1], des))

    setup_time = time.time() - setup_start
    n_kept = sum(len(v) for v in by_brand.values())
    print(f"[{TECHNIQUE}] setup: {setup_time:.1f}s ({len(brands)} marques, "
          f"{len(logo_cache)} logos en cache, max_side={args.max_side})")
    print(f"[{TECHNIQUE}] normalisation: min_logo_kp={args.min_logo_kp} "
          f"min_match_kp={args.min_match_kp} lowe_ratio={args.lowe_ratio} -> "
          f"{n_kept} logos retenus, {n_dropped} ecartes (denominateur trop petit), "
          f"{len(by_brand)} marques encore couvertes")
    if is_original(args):
        print(f"[{TECHNIQUE}] MODE ORIGINAL (defauts de normalisation reproduits tels que publies)")

    sift = _sift()
    dump = None
    if args.dump_matches:
        dump = open(args.dump_matches, "w", newline="")
        dump_w = __import__("csv").writer(dump)
        dump_w.writerow(["scr_path", "brand", "logo_file", "n_des"]
                        + [f"match_num_lowe{r}" for r in SWEEP])

    writer = StdWriter(args.output_csv)
    df = pd.read_csv(args.input_csv)
    inference_start = time.time()

    for idx, row in df.iterrows():
        t0 = time.time()
        scr_path = os.path.join(args.input_folder, row["scr_path"])
        html_path = os.path.splitext(scr_path)[0] + ".html"
        true_brand = row.get("brand", "")
        url = str(row.get("domain", "ai-generated-site.local"))
        note = ""

        if not os.path.exists(scr_path):
            writer.write_row(row["scr_path"], true_brand, 0, 0.0, None, None,
                             0.0, time.time() - t0, "screenshot_missing")
            continue

        # pre-filtre textuel — identique a l'original
        html_content = get_content(html_path) if os.path.exists(html_path) else ""
        if html_content:
            web_tokens = set(w.lower() for w in TokenSite(html_content, url).output().split())
            candidates = [b for b, toks in ground_token_dict.items()
                          if toks and (set(toks) & web_tokens)]
            note = f"token_filter:{len(candidates)}_brands"
        else:
            candidates = brands
            note = "html_missing|all_brands_compared"

        # capture SIFT UNE fois
        des_scr = screenshot_des(scr_path, args.max_side, sift)

        best_score, best_brand = 0.0, None
        if des_scr is not None and len(des_scr) >= 2:
            cand = [(b, lf, ld) for b in candidates
                    for lf, ld in by_brand.get(b, [])]
            try:
                nums = match_counts(des_scr, cand, SWEEP)
            except Exception as e:
                nums = np.zeros((len(cand), len(SWEEP)), dtype=int)
                note += f"|match_error:{e}"
            for (b, lf, ld), counts in zip(cand, nums):
                if dump is not None and counts.max() > 0:
                    dump_w.writerow([row["scr_path"], b, lf, len(ld)]
                                    + [int(c) for c in counts])
                matchNum = counts[RI]
                # garde-fou en valeur absolue : une fraction elevee obtenue avec
                # une poignee de keypoints n'est pas une reconnaissance
                if args.min_match_kp and matchNum < args.min_match_kp:
                    continue
                matchRatio = matchNum * 100.0 / len(ld)
                if matchRatio > best_score:
                    best_score, best_brand = float(matchRatio), b

        is_phish = 1 if best_score > args.threshold else 0
        p_conf = phishing_conf(best_score, args.threshold, args.conf_scale)
        pred_brand = best_brand if is_phish else None
        brand_conf = clip01(best_score / 100.0) if is_phish else 0.0
        if not is_phish and best_brand:
            note += f"|top_match={best_brand}"
        writer.write_row(row["scr_path"], true_brand, is_phish, p_conf,
                         best_score, pred_brand, brand_conf, time.time() - t0, note)
        print(f"[{TECHNIQUE}] {idx + 1}/{len(df)} {row['scr_path']} "
              f"phish={is_phish} conf={p_conf:.2f} brand={pred_brand} ({time.time()-t0:.2f}s)")

    inference_time = time.time() - inference_start
    writer.close()
    if dump is not None:
        dump.close()
    mode = ("ORIGINAL (normalisation non corrigee)" if is_original(args) else
            f"corrige (min_logo_kp={args.min_logo_kp}, "
            f"min_match_kp={args.min_match_kp}, lowe_ratio={args.lowe_ratio})")
    write_meta(args.output_csv.replace(".csv", "_meta.json"), TECHNIQUE,
               len(df), setup_time, inference_time, args.threshold,
               "SIFT_match_ratio(logo, [0..100])",
               "verdict: ratio SIFT du meilleur match > seuil ; logos+capture caches "
               f"(bench_phishzoo_fast, max_side={args.max_side}, {mode})")
    print(f"[{TECHNIQUE}] termine: {inference_time:.1f}s inference")


if __name__ == "__main__":
    main()
