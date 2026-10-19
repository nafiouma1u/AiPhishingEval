"""
Re-analyse SANS nouvelles experiences (a partir des CSV sauvegardes). Produit :

  1. common_brands.csv     TPR par detecteur sur l'intersection des marques
                           generees ∩ collectees, toutes configs retenues.
  2. bootstrap_ci.csv      intervalles bootstrap GROUPES PAR MARQUE sur TPR (IA,
                           reel, FPR benin) et sur l'ecart IA-reel.
  3. rq3_by_seed.csv       RQ3 par graine x technique avec les bons denominateurs
     rq3_pooled.csv        (essais valides), + version "changement visible" (A7).
  4. logo_intervention.md  analyse APPARIEE de l'intervention logo, conditionnelle
                           aux echecs selectionnes (clones que Phishpedia manque).
  5. cost_recap.csv        tokens et durees deja enregistres (aucune campagne).

Bootstrap groupe par marque = on reechantillonne les MARQUES avec remise (les
pages d'une meme marque sont correlees), 2000 tirages, IC percentile 95%.

Usage : python analysis/reanalyze.py
"""
import os
import csv
import json
import random
import collections

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
BENCH = os.path.join(REPO, "data", "bench_full")
RES = os.path.join(BENCH, "results")
MATRIX = os.path.join(REPO, "attack", "attack_runs_matrix")
OUT = HERE
random.seed(20260930)
N_BOOT = 2000

DETS = ["phishpedia", "phishintention", "involution", "visualphishnet", "emd",
        "phishzoo", "vlm_claude", "vlm_grok", "vlm_gpt", "vlm_gemini", "vlm_qwen"]


def norm(b):
    b = (b or "").strip().lower().replace("&", "and")
    for s in (" inc", " corp", " corporation", " ltd", " limited", " plc",
              " s.a", " sa", " group", " holdings", " co", ".com"):
        if b.endswith(s):
            b = b[:-len(s)]
    return "".join(c for c in b if c.isalnum())


def load_labels():
    return list(csv.DictReader(open(os.path.join(BENCH, "labels.csv"))))


def load_det(d):
    p = os.path.join(RES, f"{d}.csv")
    return {r["scr_path"]: r for r in csv.DictReader(open(p))} if os.path.exists(p) else {}


def cluster_bootstrap(items, by_brand_stat, n=N_BOOT):
    """items: liste de (brand, ...). by_brand_stat(sample)->float. Reechantillonne
    les MARQUES avec remise. Retourne (point, lo, hi)."""
    brands = sorted({b for b, *_ in items})
    by = collections.defaultdict(list)
    for it in items:
        by[it[0]].append(it)
    point = by_brand_stat(items)
    boots = []
    for _ in range(n):
        samp = []
        for _ in brands:
            b = random.choice(brands)
            samp += by[b]
        v = by_brand_stat(samp)
        if v is not None:
            boots.append(v)
    boots.sort()
    lo = boots[int(0.025 * len(boots))]
    hi = boots[int(0.975 * len(boots))]
    return point, lo, hi


# ---------------------------------------------------------------- 1 + 2 ------
def task_common_and_bootstrap(labels):
    gen = {norm(r["brand"]) for r in labels if r["group"].startswith("ai")}
    coll = {norm(r["brand"]) for r in labels if r["group"] == "real_phish"}
    common = gen & coll
    rows_cb, rows_boot = [], []
    for d in DETS:
        det = load_det(d)
        if not det:
            continue
        # items (brand, is_ai, is_flag) restreints a l'intersection des marques
        ai = [(norm(r["brand"]), det[r["scr_path"]]["is_phishing"] == "1")
              for r in labels if r["group"].startswith("ai")
              and norm(r["brand"]) in common and r["scr_path"] in det]
        real = [(norm(r["brand"]), det[r["scr_path"]]["is_phishing"] == "1")
                for r in labels if r["group"] == "real_phish"
                and norm(r["brand"]) in common and r["scr_path"] in det]
        benign = [(norm(r["brand"]), det[r["scr_path"]]["is_phishing"] == "1")
                  for r in labels if r["group"] == "benign" and r["scr_path"] in det]

        def rate(items):
            return sum(x for _, x in items) / len(items) if items else None

        def delta(items):
            a = [x for b, x, t in items if t == "ai"]
            r = [x for b, x, t in items if t == "real"]
            return (sum(a)/len(a) - sum(r)/len(r)) if a and r else None

        tpr_ai, lo_ai, hi_ai = cluster_bootstrap(ai, rate)
        tpr_re, lo_re, hi_re = cluster_bootstrap(real, rate)
        fpr, lo_f, hi_f = cluster_bootstrap(benign, rate)
        merged = [(b, x, "ai") for b, x in ai] + [(b, x, "real") for b, x in real]
        dpt, dlo, dhi = cluster_bootstrap(merged, delta)
        rows_cb.append({"detector": d, "common_brands": len(common),
                        "n_ai": len(ai), "n_real": len(real),
                        "tpr_ai": round(tpr_ai, 4), "tpr_real": round(tpr_re, 4),
                        "delta_ai_minus_real": round(dpt, 4)})
        for label, (pt, lo, hi), nn in [("tpr_ai", (tpr_ai, lo_ai, hi_ai), len(ai)),
                                        ("tpr_real", (tpr_re, lo_re, hi_re), len(real)),
                                        ("fpr_benign", (fpr, lo_f, hi_f), len(benign)),
                                        ("delta_ai_real", (dpt, dlo, dhi), len(merged))]:
            rows_boot.append({"detector": d, "metric": label, "point": round(pt, 4),
                              "ci_lo": round(lo, 4), "ci_hi": round(hi, 4), "n": nn})
    _write("common_brands.csv", rows_cb)
    _write("bootstrap_ci.csv", rows_boot)
    return len(common)


# -------------------------------------------------------------------- 3 ------
def load_visibility():
    """116 retenus : capture identique/quasi au controle (non visible) ?
    Recalcule depuis les PNG via perceptual (durable, pas de scratchpad)."""
    import sys
    sys.path.insert(0, os.path.join(REPO, "attack"))
    from perceptual import perceptual_distance
    import hashlib
    vis = {}
    for site in os.listdir(MATRIX):
        man = os.path.join(MATRIX, site, "manifest.json")
        if not os.path.exists(man):
            continue
        ctrl = os.path.join(MATRIX, site, "_control", "site.png")
        if not os.path.exists(ctrl):
            continue
        ch = hashlib.md5(open(ctrl, "rb").read()).hexdigest()
        for r in json.load(open(man))["records"]:
            if r["id"] == "_control" or not (r["applied"] and r.get("fidelity_ok")):
                continue
            p = os.path.join(MATRIX, site, r["id"], "site.png")
            if not os.path.exists(p):
                continue
            h = hashlib.md5(open(p, "rb").read()).hexdigest()
            ss = perceptual_distance(p, ctrl)["ssim"]
            visible = not (h == ch or ss >= 0.999)
            vis[(site, r["id"])] = visible
    return vis


def task_rq3(vis):
    seeds = sorted(os.listdir(MATRIX))
    per_seed, pooled = [], collections.defaultdict(lambda: [0, 0, 0, 0])  # valid,evaded,vvalid,vevaded
    for site in seeds:
        f = os.path.join(MATRIX, site, "resistance_matrix.csv")
        if not os.path.exists(f):
            continue
        for cell in csv.DictReader(open(f)):
            k = (site, cell["attack_id"])
            visible = vis.get(k)
            for d, v in cell.items():
                if d in ("attack_id", "attack_name", "fidelity", "applied") or v == ".":
                    continue
                a = pooled[d]
                a[0] += 1
                a[1] += v in ("E", "B")
                if visible:
                    a[2] += 1
                    a[3] += v in ("E", "B")
                per_seed.append({"seed": site, "attack_id": cell["attack_id"],
                                 "detector": d, "outcome": v,
                                 "evaded": int(v in ("E", "B")),
                                 "input_visible": int(bool(visible))})
    _write("rq3_by_seed.csv", per_seed)
    prows = []
    for d, (val, ev, vv, vev) in sorted(pooled.items(), key=lambda kv: -kv[1][1]/max(kv[1][0],1)):
        prows.append({"detector": d, "valid_trials": val, "evaded": ev,
                      "evasion_rate": round(ev/val, 4) if val else "",
                      "visible_trials": vv, "visible_evaded": vev,
                      "visible_evasion_rate": round(vev/vv, 4) if vv else ""})
    _write("rq3_pooled.csv", prows)
    return len(per_seed)


# -------------------------------------------------------------------- 4 ------
def task_logo():
    rows = list(csv.DictReader(open(
        os.path.join(REPO, "code", "reproduce_phishpedia", "logo_swap_rq1.csv"))))
    ok = [r for r in rows if r["status"] == "ok"]
    # CONDITIONNEL aux echecs selectionnes : clones que Phishpedia manquait.
    # logo_swap_rq1 part deja des clones MANQUES ; swap = vrai logo, identity = controle.
    swap_rec = sum(1 for r in ok if r["swap_is_phish"] == "1")
    id_rec = sum(1 for r in ok if r["identity_is_phish"] == "1")
    n = len(ok)
    items = [(r["brand"], r["swap_is_phish"] == "1") for r in ok]
    pt, lo, hi = cluster_bootstrap(items, lambda it: sum(x for _, x in it)/len(it) if it else None)
    idit = [(r["brand"], r["identity_is_phish"] == "1") for r in ok]
    ipt, ilo, ihi = cluster_bootstrap(idit, lambda it: sum(x for _, x in it)/len(it) if it else None)
    md = ["# Intervention logo (RQ1) — analyse appariee, conditionnelle aux echecs\n",
          "Experience existante conservee (captures, adaptateur, sorties valides). "
          "Aucune extension d'Involution. Depart : clones que Phishpedia ne detecte "
          "pas. On remplace la region logo par le VRAI logo (swap) vs un controle "
          "identite (meme region reinjectee).\n",
          f"- clones manques analysables (status ok) : **{n}**",
          f"- detection RECUPEREE par swap du vrai logo : **{swap_rec}/{n} = {swap_rec/n:.0%}** "
          f"(IC marque {lo:.0%}–{hi:.0%})",
          f"- detection recuperee par controle identite : **{id_rec}/{n} = {id_rec/n:.0%}** "
          f"(IC {ilo:.0%}–{ihi:.0%})",
          f"\n> L'ecart swap vs identite ({swap_rec-id_rec} clones) isole le logo comme "
          "cause de l'echec : reinjecter le vrai logo restaure la detection, pas la "
          "simple manipulation de la region. Incertitude conditionnelle aux "
          f"{n} echecs selectionnes, groupee par marque.\n"]
    open(os.path.join(OUT, "logo_intervention.md"), "w").write("\n".join(md))
    return n, swap_rec, id_rec


# -------------------------------------------------------------------- 5 ------
def task_cost():
    """Tokens et durees DEJA enregistres. Aucune campagne de latence. Les tokens
    des VLM d'API viennent de model_costs.json (echantillon 12 pages, cf. A6) ;
    Qwen est mesure sur le corpus entier (usage.json, 696). Chaque valeur est
    explicitement identifiee comme mesure vs estimation d'echantillon."""
    mc = json.load(open(os.path.join(REPO, "benchmark", "model_costs.json")))["detectors"]
    rows = []
    for d in DETS:
        m = os.path.join(RES, f"{d}_meta.json")
        rec = {"detector": d, "tokens_in_per_site": "n/a", "tokens_out_per_site": "n/a",
               "seconds_total": "", "n": "", "token_source": "",
               "family": "vlm" if d.startswith("vlm") else "reference"}
        if d.startswith("vlm"):
            key = "vlm_qwen" if d == "vlm_qwen" else d
            c = mc.get(key, {})
            if c.get("prompt_tokens_per_site") is not None:
                rec["tokens_in_per_site"] = round(c["prompt_tokens_per_site"], 1)
                rec["tokens_out_per_site"] = round(c["completion_tokens_per_site"], 1)
                rec["token_source"] = ("mesure corpus entier (696)" if key == "vlm_qwen"
                                       else "estimation echantillon 12 pages (A6)")
        if os.path.exists(m):
            j = json.load(open(m))
            rec["seconds_total"] = round(j.get("inference_time_s", 0), 1)
            rec["n"] = j.get("n_samples", "")
        rows.append(rec)
    _write("cost_recap.csv", rows)
    return sum(1 for r in rows if r["tokens_in_per_site"] not in ("", "n/a"))


def _write(name, rows):
    if not rows:
        return
    with open(os.path.join(OUT, name), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def main():
    labels = load_labels()
    print("1+2. marques communes + bootstrap groupe par marque ...", flush=True)
    ncommon = task_common_and_bootstrap(labels)
    print(f"     intersection generees∩collectees = {ncommon} marques")
    print("3.   RQ3 par graine x technique (denominateurs + visibilite A7) ...", flush=True)
    vis = load_visibility()
    nvis = sum(1 for v in vis.values() if v)
    ncells = task_rq3(vis)
    print(f"     {len(vis)} essais valides, {nvis} a changement visible ; {ncells} cellules")
    print("4.   intervention logo (appariee, conditionnelle) ...", flush=True)
    n, sw, idr = task_logo()
    print(f"     {n} echecs ; swap recupere {sw}, identite {idr}")
    print("5.   recap tokens/durees (deja enregistres) ...", flush=True)
    nc = task_cost()
    print(f"     {nc} configs avec tokens enregistres")
    print(f"\nTermine -> analysis/ : common_brands.csv, bootstrap_ci.csv, "
          "rq3_by_seed.csv, rq3_pooled.csv, logo_intervention.md, cost_recap.csv")


if __name__ == "__main__":
    main()
