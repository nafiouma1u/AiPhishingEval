"""
Consolide TOUT le benchmark dans un seul dossier : data/bench_full/

Regroupe les 6 jeux construits separement (4 generateurs IA, phishing reel,
benin) et FUSIONNE les resultats deja calcules des 10 detecteurs, sans rien
relancer. Apres consolidation, un seul -input_folder / -labels / -results_dir
suffit pour toutes les evaluations.

Composition :
  ai_claude    50   phishing genere par Claude        (data/multigen/claude,  kind=ai)
  ai_gemini    49   phishing genere par Gemini        (data/multigen/gemini,  kind=ai)
  ai_gpt       50   phishing genere par GPT           (data/multigen/gpt,     kind=ai)
  ai_grok      50   phishing genere par Grok          (data/multigen/grok,    kind=ai)
  real_phish  297   phishing reel APWG                (data/realphish_intl)
  benign      200   sites legitimes (web.archive)     (data/benign_v2)
  ------------------------------------------------------------------------
  total       696   dont 496 phishing / 200 benins

Les 50 pages legitimes de reference presentes dans chaque dossier multigen
(kind=real, les originaux clones par les IA) ne sont PAS reprises : elles sont
identiques d'un generateur a l'autre et font doublon avec le jeu benin v2, qui
les remplace. Elles restent disponibles dans data/multigen/<gen>/real/.

Sortie :
  data/bench_full/
    <group>/<id>/site.png (+ site.html quand il existe)
    input.csv     brand,scr_path,domain            -> pour relancer un detecteur
    labels.csv    scr_path,brand,group,generator,expected_phishing,domain,
                  source,source_scr_path
    results/<detector>.csv        fusion des 6 sources, scr_path reecrit
    results/_provenance.json      d'ou vient chaque bloc de lignes + metas source
    README.md

Usage :
  python build_bench_full.py                    # copie les images
  python build_bench_full.py -mode=symlink      # liens symboliques (0 octet)
  python build_bench_full.py -out=../data/bench_full
"""
import os
import csv
import json
import shutil
import argparse
from collections import Counter, OrderedDict

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
DATA = os.path.join(REPO, "data")

DETECTORS = ["phishpedia", "phishintention", "involution", "visualphishnet",
             "emd", "phishzoo", "vlm_claude", "vlm_gpt", "vlm_gemini", "vlm_grok",
             "vlm_qwen"]

# Detecteurs dont le resultat est produit DIRECTEMENT sur bench_full et NON par
# fusion des dossiers sources. Les fusionner ecraserait le bon fichier par des
# resultats perimes.
#   phishzoo : les dossiers sources contiennent la version "as published"
#              (normalisation non corrigee, FPR 100%). Le fichier de bench_full
#              vient d'un run avec les garde-fous (-min_logo_kp/-min_match_kp/
#              -lowe_ratio) ; l'ancienne version est dans results/_archive/.
#   vlm_qwen : modele LOCAL ajoute apres coup, score directement sur
#              bench_full ; les dossiers sources ne le contiennent pas.
DIRECT_RUN = {"phishzoo", "vlm_qwen"}

# (group, generator, dossier source, racine des images, labels, filtre, expected)
SOURCES = [
    ("ai_claude", "claude", "multigen/claude", "multigen/claude",
     "multigen/claude/labels.csv", ("kind", "ai"), 1),
    ("ai_gemini", "gemini", "multigen/gemini", "multigen/gemini",
     "multigen/gemini/labels.csv", ("kind", "ai"), 1),
    ("ai_gpt", "gpt", "multigen/gpt", "multigen/gpt",
     "multigen/gpt/labels.csv", ("kind", "ai"), 1),
    ("ai_grok", "grok", "multigen/grok", "multigen/grok",
     "multigen/grok/labels.csv", ("kind", "ai"), 1),
    ("real_phish", "", "realphish_intl", "phishing4190",
     "realphish_intl/labels.csv", ("kind", "real_phish"), 1),
    ("benign", "", "benign_v2", "benign_v2",
     "benign_v2/labels.csv", ("group", "benign"), 0),
]

STD_COLS = ["scr_path", "true_brand", "is_phishing", "phishing_confidence",
            "raw_score", "pred_brand", "brand_confidence", "time_seconds", "note"]


def sample_id(group, scr_path):
    """Identifiant stable et unique d'un echantillon dans son groupe.

    ai_*        : 'ai/<Marque>/site.png'                  -> <Marque>
    real_phish  : 'apwg_sample_4190/../2022-11-20-219685.png' -> 2022-11-20-219685
    benign      : 'adobe.com__20210701120006/site.png'    -> adobe.com__20210701120006
    """
    if group.startswith("ai_"):
        return os.path.basename(os.path.dirname(scr_path))
    if group == "real_phish":
        return os.path.splitext(os.path.basename(scr_path))[0]
    return os.path.dirname(scr_path)


def place(src, dst, mode):
    if os.path.lexists(dst):
        os.remove(dst)
    if mode == "symlink":
        os.symlink(os.path.relpath(src, os.path.dirname(dst)), dst)
    else:
        shutil.copy2(src, dst)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("-out", default=os.path.join(DATA, "bench_full"))
    p.add_argument("-mode", default="copy", choices=["copy", "symlink"],
                   help="copy = autonome et deplacable ; symlink = aucun octet duplique")
    args = p.parse_args()

    out = os.path.abspath(args.out)
    os.makedirs(out, exist_ok=True)
    os.makedirs(os.path.join(out, "results"), exist_ok=True)
    # chemin relatif au depot, comme l'attendent eval_matrix.py / eval_3way.py
    rel_results = os.path.relpath(os.path.join(out, "results"), REPO)

    label_rows, input_rows = [], []
    # (source, group) -> {ancien scr_path: nouveau scr_path} pour reecrire les resultats
    remap = OrderedDict()
    n_html = 0
    missing = []

    for group, generator, srcdir, imgroot, labels_rel, (col, val), expected in SOURCES:
        rows = [r for r in csv.DictReader(open(os.path.join(DATA, labels_rel)))
                if r.get(col) == val]
        m = {}
        for r in rows:
            old = r["scr_path"]
            sid = sample_id(group, old)
            src_png = os.path.join(DATA, imgroot, old)
            if not os.path.exists(src_png):
                missing.append(f"{group}:{old}")
                continue
            dst_dir = os.path.join(out, group, sid)
            os.makedirs(dst_dir, exist_ok=True)
            place(src_png, os.path.join(dst_dir, "site.png"), args.mode)

            src_html = os.path.splitext(src_png)[0] + ".html"
            if not os.path.exists(src_html):  # multigen/benign : site.html a cote
                src_html = os.path.join(os.path.dirname(src_png), "site.html")
            if os.path.exists(src_html):
                place(src_html, os.path.join(dst_dir, "site.html"), args.mode)
                n_html += 1

            new = os.path.join(group, sid, "site.png")
            m[old] = new
            # results_dir est constant ici (tout est fusionne dans un seul dossier),
            # mais la colonne est attendue par eval_matrix.py / eval_3way.py
            label_rows.append([new, r["brand"], group, generator, expected,
                               r.get("domain", ""), rel_results, srcdir, old])
            input_rows.append([r["brand"], new, r.get("domain", "")])
        remap[(srcdir, group)] = m
        print(f"  {group:11s} {len(m):4d} echantillons  <- data/{srcdir}")

    if missing:
        print(f"\n!! {len(missing)} images introuvables (ignorees) : {missing[:5]}")

    with open(os.path.join(out, "labels.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["scr_path", "brand", "group", "generator", "expected_phishing",
                    "domain", "results_dir", "source", "source_scr_path"])
        w.writerows(label_rows)
    with open(os.path.join(out, "input.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["brand", "scr_path", "domain"])
        w.writerows(input_rows)

    # ---- fusion des resultats deja calcules ----
    prov = {"n_samples": len(label_rows), "mode": args.mode, "detectors": {}}
    for det in DETECTORS:
        if det in DIRECT_RUN:
            existing = os.path.join(out, "results", f"{det}.csv")
            n = sum(1 for _ in csv.DictReader(open(existing))) if os.path.exists(existing) else 0
            print(f"  {det:15s} NON fusionne (run direct sur bench_full) — "
                  f"{n} lignes conservees telles quelles")
            prov["detectors"][det] = {"rows": n, "direct_run": True,
                                      "note": "produit directement sur bench_full ; "
                                              "les dossiers sources sont perimes"}
            continue
        merged, blocks, absent = [], [], []
        for (srcdir, group), m in remap.items():
            path = os.path.join(DATA, srcdir, "results", f"{det}.csv")
            if not os.path.exists(path):
                absent.append(srcdir)
                continue
            n = 0
            for r in csv.DictReader(open(path)):
                new = m.get(r["scr_path"])
                if new is None:      # ligne hors perimetre (ex: pages 'real' du multigen)
                    continue
                r["scr_path"] = new
                merged.append([r.get(c, "") for c in STD_COLS])
                n += 1
            blocks.append({"source": srcdir, "group": group, "rows": n,
                           "expected": len(m)})
        if not merged:
            print(f"  {det:15s} AUCUN resultat trouve")
            continue
        with open(os.path.join(out, "results", f"{det}.csv"), "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(STD_COLS)
            w.writerows(merged)
        # metas source conservees telles quelles
        metas = {}
        for (srcdir, _g) in remap:
            mp = os.path.join(DATA, srcdir, "results", f"{det}_meta.json")
            if os.path.exists(mp):
                metas[srcdir] = json.load(open(mp))
        prov["detectors"][det] = {"rows": len(merged), "blocks": blocks,
                                  "source_meta": metas, "sources_absentes": absent}
        flag = "" if len(merged) == len(label_rows) else f"  <-- {len(label_rows)-len(merged)} MANQUANTS"
        print(f"  {det:15s} {len(merged):4d} lignes fusionnees{flag}")

    with open(os.path.join(out, "results", "_provenance.json"), "w") as f:
        json.dump(prov, f, indent=2)

    cnt = Counter(r[2] for r in label_rows)
    n_phish = sum(1 for r in label_rows if r[4] == 1)
    with open(os.path.join(out, "README.md"), "w") as f:
        f.write("# bench_full — jeu de benchmark consolide\n\n")
        f.write("Genere par `benchmark/build_bench_full.py` "
                f"(mode `{args.mode}`). Ne pas editer a la main.\n\n")
        f.write(f"**{len(label_rows)} echantillons** : {n_phish} phishing / "
                f"{len(label_rows)-n_phish} benins. {n_html} pages ont un HTML.\n\n")
        f.write("| groupe | n | attendu | source |\n|---|---|---|---|\n")
        for group, generator, srcdir, *_ , expected in SOURCES:
            f.write(f"| `{group}` | {cnt.get(group,0)} | "
                    f"{'phishing' if expected else 'benin'} | `data/{srcdir}` |\n")
        f.write("\n## Fichiers\n\n"
                "- `labels.csv` — verite terrain (`group`, `generator`, "
                "`expected_phishing`, `domain`) + tracabilite (`source`, "
                "`source_scr_path`)\n"
                "- `input.csv` — a passer a n'importe quel `bench_*.py` pour "
                "relancer un detecteur sur l'ensemble\n"
                "- `results/<detecteur>.csv` — fusion des resultats deja calcules, "
                "schema standard inchange\n"
                "- `results/_provenance.json` — origine de chaque bloc de lignes "
                "et metas (temps, seuil) des runs d'origine\n\n"
                "## Relancer un detecteur sur l'ensemble\n\n"
                "```bash\n"
                "python run_all.py -input_csv=../data/bench_full/input.csv \\\n"
                "                  -input_folder=../data/bench_full \\\n"
                "                  -results_dir=../data/bench_full/results\n"
                "```\n")

    print(f"\n{len(label_rows)} echantillons : " +
          ", ".join(f"{g}={n}" for g, n in cnt.items()))
    print(f"  {n_phish} phishing / {len(label_rows)-n_phish} benins | "
          f"{n_html} HTML | mode={args.mode}")
    print(f"  -> {out}")


if __name__ == "__main__":
    main()
