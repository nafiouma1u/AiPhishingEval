"""
Similarite ciblee faux <-> vrai - EMD (env_emd).

Similarite EMD (couleurs/positions) de la capture entiere contre les captures
de reference de SA VRAIE marque (merge277/<marque>/T*), au lieu du meilleur
match parmi toutes les marques.

Sortie : ../../benchmark/results/simreal_emd.csv
"""
import os
import sys
import csv
import time
import argparse
import pandas as pd

from eval_emd import get_signature, get_feature

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "benchmark"))
from confidence import (SIMREAL_HEADER, resolve_brand_dir, list_screenshot_refs)

TECHNIQUE = "emd"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("-input_csv", required=True)
    parser.add_argument("-input_folder", required=True)
    parser.add_argument("-output_csv", required=True)
    parser.add_argument("-targetlist", default="../../data/targetlist/merge277")
    args = parser.parse_args()

    df = pd.read_csv(args.input_csv)

    # signatures de reference des vraies marques presentes (cache)
    brand_refs = {}
    for b in df["brand"].dropna().unique():
        bdir = resolve_brand_dir(args.targetlist, b)
        if bdir is None:
            print(f"[{TECHNIQUE}] brand '{b}' not in targetlist")
            continue
        sigs = []
        for ref in list_screenshot_refs(bdir):
            try:
                sigs.append((ref, *get_signature(ref)))
            except Exception:
                continue
        if sigs:
            brand_refs[b] = sigs
            print(f"[{TECHNIQUE}] {b}: {len(sigs)} reference screenshots")

    out = open(args.output_csv, "w", newline="")
    w = csv.writer(out)
    w.writerow(SIMREAL_HEADER)

    for idx, row in df.iterrows():
        _t0 = time.time()
        img_path = os.path.join(args.input_folder, row["scr_path"])
        true_brand = row.get("brand", "")
        sim, best_ref, note = "", "", ""

        if true_brand not in brand_refs:
            note = "true_brand_not_in_targetlist"
        elif not os.path.exists(img_path):
            note = "screenshot_missing"
        else:
            try:
                sigA, mA = get_signature(img_path)
                best = -1.0
                for ref, sigB, mB in brand_refs[true_brand]:
                    try:
                        s = float(get_feature(sigA, sigB, mA, mB))
                    except Exception:
                        continue
                    if s > best:
                        best, best_ref = s, os.path.relpath(ref, args.targetlist)
                sim = round(best, 4)
            except Exception as e:
                note = f"error:{e}"

        w.writerow([row["scr_path"], true_brand, TECHNIQUE,
                    "EMD_similarity(screenshot)", "higher=more_similar",
                    sim, len(brand_refs.get(true_brand, [])), best_ref, note,
                    round(time.time() - _t0, 4)])
        print(f"[{TECHNIQUE}] {row['scr_path']} vs real {true_brand}: sim={sim}")
    out.close()


if __name__ == "__main__":
    main()
