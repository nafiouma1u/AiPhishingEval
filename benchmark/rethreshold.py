"""
Recalcule les colonnes de VERDICT d'un CSV de resultats a un nouveau seuil,
sans relancer le detecteur.

Legitime parce que `raw_score` est independant du seuil : c'est la similarite
(ou la distance) du meilleur match sur la targetlist. Le seuil n'intervient que
sur `is_phishing`, `phishing_confidence`, `pred_brand` et `brand_confidence`.
La marque du meilleur match reste recuperable meme sur les lignes benignes :
les `bench_*.py` l'ecrivent dans `note` sous la forme `top_match=<marque>`.

Verifie contre un vrai re-run : voir benchmark/README.md (Involution 0.83->0.7,
CSV recalcule identique au CSV relance).

Usage :
  python rethreshold.py -in=../data/bench_full/results/emd.csv \
                        -out=../data/bench_full/results/emd.csv \
                        -threshold=0.94 -conf_scale=0.1
  # distance (plus petit = phishing) :
  python rethreshold.py -in=...visualphishnet.csv -threshold=1.0 -lower_is_phishing
"""
import os
import csv
import sys
import argparse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.append(HERE)
from confidence import phishing_conf, clip01  # noqa: E402

COLS = ["scr_path", "true_brand", "is_phishing", "phishing_confidence", "raw_score",
        "pred_brand", "brand_confidence", "time_seconds", "note"]


def top_match(row):
    """Marque du meilleur match, que la ligne soit flaggee ou non."""
    if row.get("pred_brand"):
        return row["pred_brand"]
    for part in str(row.get("note", "")).split("|"):
        if part.startswith("top_match="):
            b = part[len("top_match="):]
            return "" if b in ("None", "") else b
    return ""


def main():
    p = argparse.ArgumentParser()
    p.add_argument("-in", dest="src", required=True)
    p.add_argument("-out", dest="dst", default="")
    p.add_argument("-threshold", type=float, required=True)
    p.add_argument("-conf_scale", type=float, default=0.05)
    p.add_argument("-lower_is_phishing", action="store_true",
                   help="score = distance (VisualPhishNet)")
    p.add_argument("-score_max", type=float, default=1.0,
                   help="borne du score pour normaliser brand_confidence (100 pour PhishZoo)")
    args = p.parse_args()
    dst = args.dst or args.src

    rows = list(csv.DictReader(open(args.src)))
    out, changed = [], 0
    for r in rows:
        s = r.get("raw_score", "")
        if s in ("", "None", None):
            flag, score = False, None
        else:
            score = float(s)
            flag = (score <= args.threshold) if args.lower_is_phishing else (score >= args.threshold)
        brand = top_match(r)
        was = str(r.get("is_phishing", "")) == "1"
        if was != flag:
            changed += 1
        note = r.get("note", "")
        if flag:
            note = "|".join(x for x in note.split("|") if not x.startswith("top_match="))
        elif brand and "top_match=" not in note:
            note = (note + "|" if note else "") + f"top_match={brand}"
        out.append({
            "scr_path": r["scr_path"], "true_brand": r.get("true_brand", ""),
            "is_phishing": 1 if flag else 0,
            "phishing_confidence": round(phishing_conf(
                score, args.threshold, args.conf_scale,
                higher_is_phishy=not args.lower_is_phishing), 4),
            "raw_score": r.get("raw_score", ""),
            "pred_brand": brand if flag else "",
            "brand_confidence": round(clip01(score / args.score_max), 4) if (flag and score is not None) else 0.0,
            "time_seconds": r.get("time_seconds", ""), "note": note,
        })

    with open(dst, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLS)
        w.writeheader()
        w.writerows(out)
    print(f"{os.path.basename(args.src)} : seuil -> {args.threshold} | "
          f"{len(out)} lignes, {changed} verdicts modifies")
    print(f"  -> {dst}")


if __name__ == "__main__":
    main()
