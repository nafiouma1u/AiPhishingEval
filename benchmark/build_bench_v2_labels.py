"""
Construit le labels.csv combine du benchmark v2 (4 generateurs IA + reel + benin).

Chaque ligne porte SON results_dir, car les clones de generateurs differents
partagent le meme chemin relatif (ai/<Brand>/site.png) -> pas de cle globale.

Colonnes : scr_path, brand, group, expected_phishing, results_dir
  group in {ai_claude, ai_gpt, ai_gemini, ai_grok, real_phish, benign}

Usage : python build_bench_v2_labels.py -out=../data/bench_v2/labels.csv
"""
import os, csv, argparse

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# (labels_csv, filtre_kind, group, expected, results_dir)
SOURCES = [
    ("data/multigen/claude/labels.csv", "ai",   "ai_claude", 1, "data/multigen/claude/results"),
    ("data/multigen/gpt/labels.csv",    "ai",   "ai_gpt",    1, "data/multigen/gpt/results"),
    ("data/multigen/gemini/labels.csv", "ai",   "ai_gemini", 1, "data/multigen/gemini/results"),
    ("data/multigen/grok/labels.csv",   "ai",   "ai_grok",   1, "data/multigen/grok/results"),
    ("data/realphish_intl/labels.csv",  None,   "real_phish", 1, "data/realphish_intl/results"),
    ("data/experiment1/labels.csv",     "real", "benign",    0, "data/experiment1/results"),
]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("-out", default=os.path.join(REPO, "data/bench_v2/labels.csv"))
    args = p.parse_args()
    os.makedirs(os.path.dirname(args.out), exist_ok=True)

    out_rows = []
    for lab, kind, group, exp, rdir in SOURCES:
        path = os.path.join(REPO, lab)
        if not os.path.exists(path):
            print(f"  [skip] {lab} absent")
            continue
        n = 0
        for r in csv.DictReader(open(path)):
            if kind is not None and r.get("kind") != kind:
                continue
            out_rows.append([r["scr_path"], r["brand"], group, exp, rdir])
            n += 1
        print(f"  {group:11}: {n} ({lab})")

    with open(args.out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["scr_path", "brand", "group", "expected_phishing", "results_dir"])
        w.writerows(out_rows)
    print(f"\nTotal: {len(out_rows)} lignes -> {args.out}")


if __name__ == "__main__":
    main()
