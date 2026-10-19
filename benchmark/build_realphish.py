"""
Construit un jeu de VRAI phishing (phishing4190 / apwg) restreint aux marques
PRESENTES dans la targetlist (regime ou les detecteurs par reference sont censes
fonctionner ; on ecarte le biais "marque hors targetlist").

Le script :
  1. decouvre les captures .png (hors _crop_logo) sous -src ;
  2. pour chaque capture, trouve la marque visee + le domaine, dans l'ordre :
       (a) un CSV de labels (-labels_csv) a colonnes brand/scr_path[/domain]
           (ex. le data_test.csv du depot, ou un CSV livre avec le dataset) ;
       (b) sinon, le nom du dossier parent = marque (organisation par marque) ;
  3. NE GARDE que les captures dont la marque ∈ targetlist (merge277 ∩ expand277,
     comparaison insensible a la casse via confidence.norm_brand) ;
  4. option -per_brand N : au plus N captures par marque (jeu equilibre) ;
  5. ecrit input.csv (brand, scr_path, domain) et labels.csv
     (scr_path, brand, kind=real_phish, expected_phishing=1, domain).

Les chemins scr_path sont RELATIFS a -src (comme attendu par run_all.py
-input_folder=<src>). Aucune copie de fichier : on pointe sur place.

Usage :
  python build_realphish.py -src=../data/phishing4190 -out=../data/realphish_intl \
       [-labels_csv=<...>] [-per_brand=20] [-domain_col=domain]
"""
import os
import csv
import sys
import argparse

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.append(HERE)
from confidence import norm_brand  # noqa: E402

MERGE = os.path.join(REPO, "data", "targetlist", "merge277")
EXPAND = os.path.join(REPO, "data", "targetlist", "expand277")
FAKE_DOMAIN = "ai-generated-site.local"


def targetlist_brands():
    m = {norm_brand(b) for b in os.listdir(MERGE)
         if os.path.isdir(os.path.join(MERGE, b))}
    e = {norm_brand(b) for b in os.listdir(EXPAND)
         if os.path.isdir(os.path.join(EXPAND, b))}
    return m & e


def load_labels_csv(path, src):
    """{scr_path_relatif_a_src -> (brand, domain)} depuis un CSV brand/scr_path[/domain].
    scr_path du CSV peut etre relatif a src OU a un ancetre : on re-relativise sur
    le basename retrouve dans src."""
    out = {}
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            b = r.get("brand") or r.get("true_brand") or ""
            sp = r.get("scr_path") or r.get("screenshot") or r.get("path") or ""
            dom = r.get("domain") or r.get("url") or FAKE_DOMAIN
            if b and sp:
                out[os.path.basename(sp)] = (b, dom)
    return out


def discover_pngs(src):
    for root, _, files in os.walk(src):
        for fn in sorted(files):
            if fn.lower().endswith(".png") and not fn.endswith("_crop_logo.png"):
                yield os.path.join(root, fn)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("-src", required=True, help="dossier du dataset de phishing reel")
    p.add_argument("-out", required=True)
    p.add_argument("-labels_csv", default=None,
                   help="CSV de labels (brand/scr_path[/domain]) ; sinon marque = dossier parent")
    p.add_argument("-per_brand", type=int, default=0, help="max captures par marque (0 = illimite)")
    p.add_argument("-require_html", default="no", choices=["yes", "no"],
                   help="ne garder que les captures ayant un .html a cote")
    args = p.parse_args()

    src = os.path.abspath(args.src)
    out = os.path.abspath(args.out)
    os.makedirs(out, exist_ok=True)
    tl = targetlist_brands()
    print(f"targetlist : {len(tl)} marques exploitables")

    label_map = load_labels_csv(args.labels_csv, src) if args.labels_csv else {}
    if label_map:
        print(f"labels CSV : {len(label_map)} entrees ({args.labels_csv})")

    input_rows, label_rows = [], []
    per_brand_count = {}
    n_seen = n_kept = n_no_brand = n_out_tl = n_no_html = 0

    for png in discover_pngs(src):
        n_seen += 1
        base = os.path.basename(png)
        # marque + domaine
        if base in label_map:
            brand, domain = label_map[base]
        else:
            brand = os.path.basename(os.path.dirname(png))
            domain = FAKE_DOMAIN
        if not brand:
            n_no_brand += 1
            continue
        if norm_brand(brand) not in tl:      # HORS targetlist -> ecarte
            n_out_tl += 1
            continue
        if args.require_html == "yes" and not os.path.exists(os.path.splitext(png)[0] + ".html"):
            n_no_html += 1
            continue
        key = norm_brand(brand)
        if args.per_brand and per_brand_count.get(key, 0) >= args.per_brand:
            continue
        per_brand_count[key] = per_brand_count.get(key, 0) + 1
        rel = os.path.relpath(png, src)
        input_rows.append([brand, rel, domain])
        label_rows.append([rel, brand, "real_phish", 1, domain])
        n_kept += 1

    with open(os.path.join(out, "input.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["brand", "scr_path", "domain"]); w.writerows(input_rows)
    with open(os.path.join(out, "labels.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["scr_path", "brand", "kind", "expected_phishing", "domain"])
        w.writerows(label_rows)

    n_brands = len(per_brand_count)
    print(f"\nCaptures scannees : {n_seen}")
    print(f"  gardees (marque ∈ targetlist) : {n_kept}  sur {n_brands} marques")
    print(f"  ecartees hors targetlist      : {n_out_tl}")
    print(f"  sans marque                   : {n_no_brand}")
    if args.require_html == "yes":
        print(f"  sans HTML                     : {n_no_html}")
    print(f"\ninput.csv / labels.csv ecrits dans {out}")
    print(f"Suite :\n"
          f"  run_all.py -input_csv={out}/input.csv -input_folder={src} -results_dir={out}/results -techniques=...,vlm\n"
          f"  exp1_eval.py -results_dir={out}/results -labels={out}/labels.csv")


if __name__ == "__main__":
    main()
