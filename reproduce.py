#!/usr/bin/env python3
"""
Reproducible pipeline entry point (Level 1 — no model, no API, no download).

Recomputes the paper's headline detector table (the flag rates of Table III,
for all 11 configurations) *from the released per-page verdicts shipped in this
repository* and writes a single results CSV. Every number is derived on the fly
from:

  - data/bench_full/labels.csv            (page -> brand, group, label)
  - data/bench_full/results/<detector>.csv (one per-page verdict per detector)

so running this proves the reported arithmetic is reproducible from the
released data alone. The manuscript under paper/ is never read.

It then checks the recomputed table against the committed reference
data/bench_full/final_summary.csv and fails (exit 1) on any divergence.

Usage:
  python reproduce.py                 # -> out/results_summary.csv
  python reproduce.py -out_dir=build  # choose the output directory
  python reproduce.py -no_check       # recompute only, skip the reference check
"""
import os
import sys
import csv
import shutil
import argparse
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
SUMMARY = os.path.join(HERE, "benchmark", "final_summary.py")
LABELS = os.path.join(HERE, "data", "bench_full", "labels.csv")
RESULTS_DIR = os.path.join(HERE, "data", "bench_full", "results")
REFERENCE = os.path.join(HERE, "data", "bench_full", "final_summary.csv")


def read_rows(path):
    with open(path, newline="") as f:
        return list(csv.reader(f))


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("-out_dir", default=os.path.join(HERE, "out"),
                   help="directory for the output CSV (default: ./out)")
    p.add_argument("-no_check", action="store_true",
                   help="recompute only, do not compare to the committed reference")
    args = p.parse_args()

    out_dir = os.path.abspath(args.out_dir)
    os.makedirs(out_dir, exist_ok=True)

    for required in (LABELS, RESULTS_DIR, SUMMARY):
        if not os.path.exists(required):
            sys.exit(f"ERROR: missing required input: {required}")

    # Recompute the headline table from the released per-page CSVs. -fig=no keeps
    # the step dependency-free (standard library only; no matplotlib).
    cmd = [sys.executable, SUMMARY,
           f"-labels={LABELS}",
           f"-results_dir={RESULTS_DIR}",
           f"-out_dir={out_dir}",
           "-fig=no"]
    print("Recomputing headline table from released per-page verdicts...")
    print("  " + " ".join(cmd))
    subprocess.run(cmd, check=True)

    recomputed = os.path.join(out_dir, "final_summary.csv")
    results_csv = os.path.join(out_dir, "results_summary.csv")
    shutil.copyfile(recomputed, results_csv)
    print(f"\nResults CSV written: {results_csv}")

    if args.no_check:
        return

    if not os.path.exists(REFERENCE):
        sys.exit(f"ERROR: committed reference not found: {REFERENCE}")
    if read_rows(recomputed) == read_rows(REFERENCE):
        print("REPRODUCIBILITY CHECK: PASS — recomputed table matches "
              "the committed data/bench_full/final_summary.csv")
    else:
        sys.exit("REPRODUCIBILITY CHECK: FAIL — recomputed table differs from "
                 f"the committed reference ({REFERENCE}). The released summary "
                 "is out of sync with the per-page verdicts.")


if __name__ == "__main__":
    main()
