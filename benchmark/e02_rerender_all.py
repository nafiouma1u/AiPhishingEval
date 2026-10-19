"""
E02 — re-rendu CANONIQUE de tout le HTML conserve, dans un run versionne neuf.
Ne remplace AUCUNE capture historique (E00/E02) : ecrit sous
data/runs/run03_canonical_render/.

Couvre : 199 clones IA (bench_full), 5 controles RQ3 (seedset), toutes les
variantes d'attaque (attack_runs_matrix, y compris les _control et les variantes
rejetees dont le HTML est conserve).

N'utilise QUE render_canonical (procedure unique). Ecrit un manifeste avec
dimensions et empreintes, et copie le HTML a cote de chaque PNG (contrat des
detecteurs qui lisent <stem>.html).

Les captures APWG et benignes ne sont PAS re-rendues (leur image sauvegardee est
l'entree fixe) : elles n'ont pas de HTML source ici de toute facon.

Usage : python benchmark/e02_rerender_all.py           # tout
        python benchmark/e02_rerender_all.py -only=clones|controls|variants
"""
import os
import sys
import csv
import glob
import json
import shutil
import argparse

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(REPO, "attack"))
OUTROOT = os.path.join(REPO, "data", "runs", "run03_canonical_render")
BENCH = os.path.join(REPO, "data", "bench_full")
SEED = os.path.join(REPO, "attack", "seedset_detected5")
MATRIX = os.path.join(REPO, "attack", "attack_runs_matrix")


def targets(which):
    """(categorie, cle, html_src, domaine) pour chaque page a rerendre."""
    out = []
    if which in ("all", "clones"):
        for h in sorted(glob.glob(os.path.join(BENCH, "ai_*", "*", "site.html"))):
            gen = os.path.basename(os.path.dirname(os.path.dirname(h)))
            brand = os.path.basename(os.path.dirname(h))
            out.append(("clone", f"{gen}/{brand}", h, "ai-generated-site.local"))
    if which in ("all", "controls"):
        man = {s["id"]: s for s in
               json.load(open(os.path.join(SEED, "manifest.json")))["samples"]}
        for b, m in man.items():
            h = os.path.join(SEED, b, "site.html")
            if os.path.isfile(h):
                out.append(("control", b, h, m["domain"]))
    if which in ("all", "variants"):
        for h in sorted(glob.glob(os.path.join(MATRIX, "*", "*", "site.html"))):
            brand = os.path.basename(os.path.dirname(os.path.dirname(h)))
            tid = os.path.basename(os.path.dirname(h))
            out.append(("variant", f"{brand}/{tid}", h, "ai-generated-site.local"))
    return out


def main():
    from render_canonical import make_driver, render_canonical, CANONICAL
    ap = argparse.ArgumentParser()
    ap.add_argument("-only", default="all",
                    choices=["all", "clones", "controls", "variants"])
    args = ap.parse_args()

    tg = targets(args.only)
    os.makedirs(OUTROOT, exist_ok=True)
    json.dump(CANONICAL, open(os.path.join(OUTROOT, "render_config.json"), "w"),
              indent=2, ensure_ascii=False)
    print(f"{len(tg)} pages a rerendre (canonique) -> {OUTROOT}")

    d = make_driver()
    rows, fail = [], 0
    try:
        for i, (cat, key, html, domain) in enumerate(tg, 1):
            safe = key.replace("/", "__").replace(" ", "_")
            out_png = os.path.join(OUTROOT, cat, safe, "site.png")
            try:
                shutil.copy(html, out_png.replace("site.png", "src_input.html"))  # HTML source fige
            except Exception:
                os.makedirs(os.path.dirname(out_png), exist_ok=True)
                shutil.copy(html, out_png.replace("site.png", "src_input.html"))
            try:
                m = render_canonical(html, out_png, driver=d)
                rows.append({"category": cat, "key": key, "domain": domain,
                             "scr_path": os.path.relpath(out_png, OUTROOT),
                             "width": m["width"], "height": m["height"],
                             "height_capped": m["height_capped"],
                             "sha256": m["sha256"], "bytes": m["bytes"],
                             "blocked_external_requests": m["blocked_external_requests"]})
            except Exception as e:
                fail += 1
                rows.append({"category": cat, "key": key, "domain": domain,
                             "scr_path": "", "width": "", "height": "",
                             "height_capped": "", "sha256": "", "bytes": "",
                             "blocked_external_requests": "", "error": str(e)[:100]})
            if i % 40 == 0:
                print(f"  {i}/{len(tg)}")
    finally:
        d.quit()

    fields = ["category", "key", "domain", "scr_path", "width", "height",
              "height_capped", "sha256", "bytes", "blocked_external_requests", "error"]
    with open(os.path.join(OUTROOT, "render_manifest.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in fields})

    ok = sum(1 for r in rows if r["scr_path"])
    blk = sum(int(r["blocked_external_requests"] or 0) for r in rows)
    import collections
    bycat = collections.Counter(r["category"] for r in rows if r["scr_path"])
    print(f"\nrendus OK {ok}/{len(tg)} (echecs {fail}) | requetes externes bloquees total {blk}")
    print("  par categorie:", dict(bycat))
    print(f"-> {OUTROOT}/render_manifest.csv, render_config.json")


if __name__ == "__main__":
    main()
