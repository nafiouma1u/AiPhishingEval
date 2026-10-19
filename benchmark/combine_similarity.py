"""
Merge, per screenshot and per technique:
  1. sim vs the REAL site of the targeted brand (simreal_<technique>.csv)
  2. the HIGHEST similarity across all brands + the matching site
     (bench <technique>.csv -> raw_score column)
  3. the phishing verdict and predicted brand (bench <technique>.csv)

ALL similarities are NORMALIZED to [0,1] with the convention
higher = more_similar (VisualPhishNet's L2 distance is therefore inverted via
1/(1+d)). Native raw scores are kept alongside (*_raw columns).
Each technique's per-screenshot processing time is included.

Output:
  results/similarity_full.csv  (long format, 1 row per screenshot x technique)
  console table

Usage: python combine_similarity.py [-results_dir=results]
"""
import os
import csv
import sys
import json
import argparse

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from confidence import normalize_similarity

TECHNIQUES = ["phishpedia", "phishintention", "visualphishnet",
              "emd", "phishzoo", "involution"]

# decision thresholds (fallback if <tech>_meta.json is missing)
DEFAULT_THRESHOLDS = {
    "phishpedia": 0.83, "phishintention": 0.83, "involution": 0.83,
    "emd": 0.6, "phishzoo": 40.0, "visualphishnet": 1.0,
}


def load_threshold(results_dir, tech):
    """Native decision threshold from <tech>_meta.json, else default."""
    path = os.path.join(results_dir, f"{tech}_meta.json")
    if os.path.exists(path):
        try:
            with open(path) as f:
                return json.load(f).get("threshold", DEFAULT_THRESHOLDS.get(tech))
        except Exception:
            pass
    return DEFAULT_THRESHOLDS.get(tech)


def parse_top_brand(bench_row):
    """Brand of the best match in a bench <technique>.csv row."""
    if bench_row.get("pred_brand"):
        return bench_row["pred_brand"]
    note = bench_row.get("note", "")
    if "top_match=" in note:
        return note.split("top_match=")[1].split("|")[0].strip()
    return "-"


def load_bench(results_dir, tech):
    """{scr_path: dict(top_raw, top_brand, is_phishing, pred_brand)}."""
    path = os.path.join(results_dir, f"{tech}.csv")
    out = {}
    if not os.path.exists(path):
        return out
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            out[r["scr_path"]] = {
                "top_raw": r["raw_score"],
                "top_brand": parse_top_brand(r),
                "is_phishing": r.get("is_phishing", ""),
                "pred_brand": r.get("pred_brand", "") or "-",
            }
    return out


def load_simreal(results_dir, tech):
    path = os.path.join(results_dir, f"simreal_{tech}.csv")
    out = {}
    if not os.path.exists(path):
        return out
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            out[r["scr_path"]] = r
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("-results_dir", default=os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "results"))
    args = parser.parse_args()
    rd = os.path.abspath(args.results_dir)

    missing_bench = [t for t in TECHNIQUES
                     if not os.path.exists(os.path.join(rd, f"{t}.csv"))]
    if missing_bench:
        print("WARNING: bench files missing for the phishing verdict / "
              "'top similarity' columns -> " + ", ".join(missing_bench))
        print("  (run run_all.py to regenerate <technique>.csv)\n")

    combined, captures = {}, set()
    for tech in TECHNIQUES:
        sim = load_simreal(rd, tech)
        bench = load_bench(rd, tech)
        for cap, r in sim.items():
            captures.add(cap)
            st, direction = r["score_type"], r["direction"]
            b = bench.get(cap, {})
            is_phish = b.get("is_phishing", "")
            flag = {"1": "yes", "0": "no"}.get(str(is_phish), "?")
            thr_raw = load_threshold(rd, tech)
            combined.setdefault(cap, {})[tech] = {
                "true_brand": r["true_brand"],
                "score_type": st,
                "is_phishing_flagged": flag,
                "predicted_brand": b.get("pred_brand", "-"),
                "threshold": thr_raw,
                "threshold_norm": normalize_similarity(thr_raw, st, direction),
                "sim_true_raw": r["real_vs_fake_similarity"],
                "sim_true_norm": normalize_similarity(
                    r["real_vs_fake_similarity"], st, direction),
                "ref_true_brand": r["best_reference"],
                "top_raw": b.get("top_raw", ""),
                "top_norm": normalize_similarity(b.get("top_raw", ""), st, direction),
                "top_brand": b.get("top_brand", "-"),
                "time_seconds": r.get("time_seconds", ""),
            }

    out_path = os.path.join(rd, "similarity_full.csv")
    with open(out_path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["scr_path", "true_brand", "technique",
                    "is_phishing_flagged", "predicted_brand",
                    "sim_true_norm", "top_norm", "th", "top_brand",
                    "time_seconds", "threshold", "sim_true_raw", "top_raw",
                    "score_type", "ref_true_brand"])
        for cap in sorted(captures):
            for tech in TECHNIQUES:
                d = combined.get(cap, {}).get(tech)
                if not d:
                    continue
                w.writerow([cap, d["true_brand"], tech,
                            d["is_phishing_flagged"], d["predicted_brand"],
                            d["sim_true_norm"], d["top_norm"], d["threshold_norm"],
                            d["top_brand"], d["time_seconds"], d["threshold"],
                            d["sim_true_raw"], d["top_raw"],
                            d["score_type"], d["ref_true_brand"]])

    # console
    for cap in sorted(captures):
        tb = next((combined[cap][t]["true_brand"] for t in TECHNIQUES
                   if t in combined.get(cap, {})), "")
        print(f"\n### {cap}   (true brand: {tb})")
        print("  all similarities normalized to [0,1], higher = more similar\n")
        print(f"  {'technique':>15} | {'phishing?':>9} | {'pred brand':<16} | "
              f"{'sim(real)':>9} | {'sim(max)':>8} | {'thresh':>6} | "
              f"{'max brand':<16} | time(s)")
        print(f"  {'-'*15}-+-{'-'*9}-+-{'-'*16}-+-{'-'*9}-+-{'-'*8}-+-{'-'*6}-+-"
              f"{'-'*16}-+--------")
        for tech in TECHNIQUES:
            d = combined.get(cap, {}).get(tech)
            if not d:
                continue
            mx = d["top_brand"]
            if mx and mx not in ("-", "") and tb and mx.lower() != tb.lower():
                mx += " (!=)"
            print(f"  {tech:>15} | {d['is_phishing_flagged']:>9} | "
                  f"{d['predicted_brand']:<16} | {str(d['sim_true_norm']):>9} | "
                  f"{str(d['top_norm']):>8} | {str(d['threshold_norm']):>6} | "
                  f"{mx:<16} | {d['time_seconds']}")
    print(f"\nWritten: {out_path}")


if __name__ == "__main__":
    main()
