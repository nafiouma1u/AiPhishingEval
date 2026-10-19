"""
Combine plusieurs jeux (labels.csv) en UN seul input.csv + labels.csv a chemins
ABSOLUS, pour scorer positifs (phishing) + negatifs (benin) ensemble et obtenir
FPR / ROC / AUC dans exp1_eval.

Les scr_path deviennent ABSOLUS : run_all.py peut alors etre lance avec
-input_folder=/ (ignore) puisque os.path.join(folder, abspath) = abspath.

Usage :
  python combine_sets.py -out=../data/realphish_bench \
      -set=../data/realphish_intl:../data/phishing4190 \
      -set=../data/experiment1:REAL_ONLY

  Chaque -set = <dir_du_labels.csv>:<input_folder_des_scr_path>
  (REAL_ONLY = filtre special : ne garde que les lignes kind commençant par 'real'
   et expected_phishing=0 -> les benins du jeu experiment1).
"""
import os
import csv
import argparse


def load(labels_dir, base_folder, real_only):
    path = os.path.join(labels_dir, "labels.csv")
    rows = []
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            if real_only and not (r["expected_phishing"] == "0"):
                continue
            absp = os.path.abspath(os.path.join(base_folder, r["scr_path"]))
            if not os.path.exists(absp):
                continue
            rows.append({**r, "abs": absp})
    return rows


def main():
    p = argparse.ArgumentParser()
    p.add_argument("-out", required=True)
    p.add_argument("-set", action="append", required=True,
                   help="<labels_dir>:<input_folder>  (input_folder=REAL_ONLY pour ne garder que les benins)")
    args = p.parse_args()

    out = os.path.abspath(args.out)
    os.makedirs(out, exist_ok=True)
    input_rows, label_rows = [], []
    seen = set()
    for spec in args.set:
        labels_dir, folder = spec.split(":", 1)
        real_only = folder == "REAL_ONLY"
        base = labels_dir if real_only else folder
        rows = load(labels_dir, base, real_only)
        for r in rows:
            if r["abs"] in seen:
                continue
            seen.add(r["abs"])
            input_rows.append([r["brand"], r["abs"], r["domain"]])
            label_rows.append([r["abs"], r["brand"], r["kind"],
                               r["expected_phishing"], r["domain"]])
        n_pos = sum(1 for r in rows if r["expected_phishing"] == "1")
        print(f"  {labels_dir}: +{len(rows)} lignes ({n_pos} phishing, {len(rows)-n_pos} benin)")

    with open(os.path.join(out, "input.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["brand", "scr_path", "domain"]); w.writerows(input_rows)
    with open(os.path.join(out, "labels.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["scr_path", "brand", "kind", "expected_phishing", "domain"])
        w.writerows(label_rows)
    n_pos = sum(1 for r in label_rows if r[3] == "1")
    print(f"\nTotal : {len(label_rows)} captures ({n_pos} phishing + {len(label_rows)-n_pos} benin)")
    print(f"input.csv / labels.csv ecrits dans {out}")
    print(f"Scorer avec :\n"
          f"  run_all.py -input_csv={out}/input.csv -input_folder=/ -results_dir={out}/results -techniques=...,vlm\n"
          f"  exp1_eval.py -results_dir={out}/results -labels={out}/labels.csv "
          f"-pos_label='phishing réel'")


if __name__ == "__main__":
    main()
