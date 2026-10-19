"""
Similarite ciblee faux <-> vrai - PhishZoo (env_phishzoo).

Ratio d'appariement SIFT entre la capture (faux site) et les logos de
reference de SA VRAIE marque (expand277/<marque>), au lieu du meilleur match.

Sortie : ../../benchmark/results/simreal_phishzoo.csv
"""
import os
import sys
import csv
import time
import argparse
import pandas as pd

from eval_phishzoo import SIFT

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "benchmark"))
from confidence import SIMREAL_HEADER, resolve_brand_dir

TECHNIQUE = "phishzoo"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("-input_csv", required=True)
    parser.add_argument("-input_folder", required=True)
    parser.add_argument("-output_csv", required=True)
    parser.add_argument("-targetlist", default="../../data/targetlist/expand277")
    args = parser.parse_args()

    df = pd.read_csv(args.input_csv)

    out = open(args.output_csv, "w", newline="")
    w = csv.writer(out)
    w.writerow(SIMREAL_HEADER)

    for idx, row in df.iterrows():
        _t0 = time.time()
        scr_path = os.path.join(args.input_folder, row["scr_path"])
        true_brand = row.get("brand", "")
        sim, best_ref, note = "", "", ""
        bdir = resolve_brand_dir(args.targetlist, true_brand)

        if bdir is None:
            note = "true_brand_not_in_targetlist"
        elif not os.path.exists(scr_path):
            note = "screenshot_missing"
        else:
            try:
                _, maxfile, maxscore = SIFT(scr_path, bdir).match()
                sim = round(float(maxscore), 4)
                if maxfile:
                    best_ref = os.path.relpath(str(maxfile), args.targetlist)
            except Exception as e:
                note = f"error:{e}"

        w.writerow([row["scr_path"], true_brand, TECHNIQUE,
                    "SIFT_match_ratio(logo,[0..100])", "higher=more_similar",
                    sim, "", best_ref, note, round(time.time() - _t0, 4)])
        print(f"[{TECHNIQUE}] {row['scr_path']} vs real {true_brand}: sim={sim}")
    out.close()


if __name__ == "__main__":
    main()
