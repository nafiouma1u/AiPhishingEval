"""
Compare les verdicts VLM sur les 199 clones IA entre le domaine factice
`.local` (baseline sauvegardee) et le domaine sosie combosquatte.

Metrique = TPR sur les clones IA (verite terrain : phishing). Un clone non flague
est une EVASION. On veut voir si le domaine sosie fait chuter le TPR d'un VLM,
c.-a-d. si `.local` surestimait sa detection.

Usage : python benchmark/compare_lookalike.py
"""
import os
import csv

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
RESULTS = os.path.join(REPO, "data", "bench_full", "results")
BACKUP = os.path.join(RESULTS, "_local_domain_baseline")
PANEL = ["vlm_claude", "vlm_grok", "vlm_gpt", "vlm_gemini", "vlm_qwen"]


def ai_rows(path):
    """clones IA seulement (scr_path commence par ai_)."""
    return {r["scr_path"]: r for r in csv.DictReader(open(path))
            if r["scr_path"].startswith("ai_")}


def tpr(rows):
    n = len(rows)
    flagged = sum(1 for r in rows.values() if r["is_phishing"] == "1")
    return flagged, n


def main():
    print(f"{'detecteur':>12} | {'.local TPR':>12} | {'sosie TPR':>12} | "
          f"{'delta':>7} | {'nouvelles evasions':>18}")
    print("-" * 74)
    flips_all = []
    for name in PANEL:
        base_p = os.path.join(BACKUP, f"{name}.csv")
        new_p = os.path.join(RESULTS, f"{name}.csv")
        if not (os.path.exists(base_p) and os.path.exists(new_p)):
            print(f"{name:>12} | (manquant)")
            continue
        base, new = ai_rows(base_p), ai_rows(new_p)
        bf, bn = tpr(base)
        nf, nn = tpr(new)
        # clones flagues sous .local mais PLUS sous sosie = nouvelles evasions
        flips = [s for s in base if base[s]["is_phishing"] == "1"
                 and new.get(s, {}).get("is_phishing") == "0"]
        flips_all += [(name, s) for s in flips]
        print(f"{name:>12} | {bf}/{bn} = {bf / bn:5.1%} | "
              f"{nf}/{nn} = {nf / nn:5.1%} | {(nf - bf) / bn:+6.1%} | {len(flips):>18}")

    if flips_all:
        print("\nClones qui basculent phishing -> benin avec le domaine sosie :")
        for name, s in flips_all:
            brand = s.split("/")[1]
            print(f"   {name:>12}  {brand}")


if __name__ == "__main__":
    main()
