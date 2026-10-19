"""
Evaluation EQUITABLE en 3 groupes, par detecteur :
  - AI-phishing   (clones generes par IA)  -> on veut un TPR eleve
  - Real-phishing (phishing reel in-targetlist) -> on veut un TPR eleve
  - Benign        (vrais sites, domaine legitime) -> on veut un FPR bas

Lit un labels.csv combine (colonnes : scr_path, brand, group, expected_phishing)
et cherche les <detecteur>.csv dans PLUSIEURS -results dirs (pour reutiliser des
scores deja calcules dans des dossiers differents, sans re-scorer). Le matching
se fait par scr_path (chaines uniques entre jeux).

Sorties : eval3_summary.csv + figures papier (anglais, monochrome, PDF) :
  fig_3way_detection.pdf : 3 barres/detecteur (AI TPR, Real TPR, Benign FPR)
  fig_3way_brand.pdf     : exactitude marque (AI vs Real)

Usage :
  python eval_3way.py -labels=../data/bench_fair/labels.csv \
     -results=../data/experiment1/results,../data/realphish_intl/results \
     -out_dir=../data/bench_fair
"""
import os
import csv
import argparse

TECHS = ["phishpedia", "phishintention", "visualphishnet", "emd",
         "phishzoo", "involution", "vlm"]
DISPLAY = {"phishpedia": "Phishpedia", "phishintention": "PhishIntention",
           "visualphishnet": "VisualPhishNet", "emd": "EMD", "phishzoo": "PhishZoo",
           "involution": "Involution", "vlm": "VLM"}
GROUPS = ["ai_phish", "real_phish", "benign"]
GLABEL = {"ai_phish": "AI phishing", "real_phish": "Real phishing", "benign": "Benign"}

DARK, MID, LIGHT, EDGE, GRID, INK = "#2b2b2b", "#7a7a7a", "#cfcfcf", "#000000", "#e6e6e6", "#000000"


def nb(s):
    return str(s).strip().lower().replace("_", " ")


def load_labels(path):
    lab = {}
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            lab[r["scr_path"]] = r
    return lab


def load_detector(results_dirs, tech):
    """Fusionne <tech>.csv trouve dans plusieurs dossiers (par scr_path)."""
    out = {}
    for d in results_dirs:
        p = os.path.join(d, f"{tech}.csv")
        if not os.path.exists(p):
            continue
        with open(p, newline="") as f:
            for r in csv.DictReader(f):
                out.setdefault(r["scr_path"], r)   # 1re occurrence gardee
    return out


def safe_div(a, b):
    return (a / b) if b else None


def pct(x):
    return "-" if x is None else f"{100*x:.1f}%"


def evaluate(labels, results_dirs):
    rows = []
    for tech in TECHS:
        data = load_detector(results_dirs, tech)
        if not data:
            continue
        # compteurs par groupe
        g = {grp: {"n": 0, "flag": 0, "correct": 0, "det": 0} for grp in GROUPS}
        missing = 0
        for scr, lb in labels.items():
            grp = lb["group"]
            if grp not in g:
                continue
            r = data.get(scr)
            if r is None:
                missing += 1
                continue
            g[grp]["n"] += 1
            flagged = str(r.get("is_phishing", "")) == "1"
            if flagged:
                g[grp]["flag"] += 1
                if grp != "benign":
                    g[grp]["det"] += 1
                    if nb(r.get("pred_brand", "")) == nb(lb["brand"]):
                        g[grp]["correct"] += 1
        row = {"technique": tech, "missing": missing}
        for grp in GROUPS:
            n = g[grp]["n"]
            row[f"{grp}_n"] = n
            if grp == "benign":
                row["benign_fpr"] = safe_div(g[grp]["flag"], n)
            else:
                row[f"{grp}_tpr"] = safe_div(g[grp]["flag"], n)
                row[f"{grp}_tpr_ok"] = safe_div(g[grp]["correct"], n)
                row[f"{grp}_brand"] = safe_div(g[grp]["correct"], g[grp]["det"])
                row[f"{grp}_det"] = g[grp]["det"]
                row[f"{grp}_correct"] = g[grp]["correct"]
        rows.append(row)
    return rows


def make_figures(rows, out_dir, png=True, width=7.0):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    plt.rcParams.update({"font.size": 11, "font.family": "sans-serif",
                         "axes.edgecolor": "#444", "axes.linewidth": 0.8,
                         "pdf.fonttype": 42, "ps.fonttype": 42})
    # tri : balanced (AI TPR + Real TPR + (1-FPR)) / 3
    def score(r):
        a = r.get("ai_phish_tpr") or 0; b = r.get("real_phish_tpr") or 0
        f = r.get("benign_fpr"); f = 0 if f is None else f
        return (a + b + (1 - f)) / 3
    rows = sorted(rows, key=score, reverse=True)
    labels = [DISPLAY.get(r["technique"], r["technique"]) for r in rows]
    x = np.arange(len(rows)); w = 0.26
    written = []

    def style(ax, ymax=1.18):
        ax.set_ylim(0, ymax); ax.set_yticks(np.linspace(0, 1, 6))
        ax.set_yticklabels([f"{int(v*100)}%" for v in np.linspace(0, 1, 6)])
        ax.set_xticks(x); ax.set_xticklabels(labels, rotation=22, ha="right")
        ax.grid(axis="y", color=GRID, linewidth=0.7); ax.set_axisbelow(True)
        for s in ("top", "right"): ax.spines[s].set_visible(False)

    def bl(ax, bars):
        for b in bars:
            h = b.get_height()
            ax.text(b.get_x() + b.get_width()/2, h + 0.015, f"{h*100:.0f}%",
                    ha="center", va="bottom", fontsize=7.5, color=INK)

    # --- Fig 1 : 3-way detection ---
    fig, ax = plt.subplots(figsize=(width, 4.0))
    a = ax.bar(x - w, [r.get("ai_phish_tpr") or 0 for r in rows], w,
               color=DARK, edgecolor=EDGE, linewidth=0.5, label="AI phishing TPR")
    b = ax.bar(x, [r.get("real_phish_tpr") or 0 for r in rows], w,
               color=MID, edgecolor=EDGE, linewidth=0.5, label="Real phishing TPR")
    c = ax.bar(x + w, [r.get("benign_fpr") or 0 for r in rows], w,
               color=LIGHT, edgecolor=EDGE, linewidth=0.5, hatch="////", label="Benign FPR")
    bl(ax, a); bl(ax, b); bl(ax, c)
    ax.set_ylabel("Rate")
    ax.legend(frameon=False, fontsize=8.5, ncol=3, loc="upper center", bbox_to_anchor=(0.5, 1.12))
    style(ax)
    p = os.path.join(out_dir, "fig_3way_detection.pdf")
    os.makedirs(out_dir, exist_ok=True)
    fig.savefig(p, bbox_inches="tight")
    if png: fig.savefig(p.replace(".pdf", ".png"), bbox_inches="tight", dpi=150)
    plt.close(fig); written.append(p)

    # --- Fig 2 : brand accuracy AI vs Real ---
    fig, ax = plt.subplots(figsize=(width, 4.0))
    a = ax.bar(x - w/2, [r.get("ai_phish_brand") or 0 for r in rows], w,
               color=DARK, edgecolor=EDGE, linewidth=0.5, label="AI phishing")
    b = ax.bar(x + w/2, [r.get("real_phish_brand") or 0 for r in rows], w,
               color=LIGHT, edgecolor=EDGE, linewidth=0.5, hatch="////", label="Real phishing")
    bl(ax, a); bl(ax, b)
    ax.set_ylabel("Brand accuracy (among detected)")
    ax.legend(frameon=False, fontsize=9, loc="upper right")
    style(ax)
    p = os.path.join(out_dir, "fig_3way_brand.pdf")
    fig.savefig(p, bbox_inches="tight")
    if png: fig.savefig(p.replace(".pdf", ".png"), bbox_inches="tight", dpi=150)
    plt.close(fig); written.append(p)
    return written


def main():
    p = argparse.ArgumentParser()
    p.add_argument("-labels", required=True)
    p.add_argument("-results", required=True, help="dossiers de resultats (csv, separes par des virgules)")
    p.add_argument("-out_dir", required=True)
    p.add_argument("-plots", default="yes", choices=["yes", "no"])
    args = p.parse_args()

    labels = load_labels(args.labels)
    results_dirs = [os.path.abspath(d.strip()) for d in args.results.split(",") if d.strip()]
    from collections import Counter
    gc = Counter(l["group"] for l in labels.values())
    print("Verite terrain :", ", ".join(f"{gc[g]} {GLABEL.get(g,g)}" for g in GROUPS if g in gc), "\n")

    rows = evaluate(labels, results_dirs)
    if not rows:
        print("Aucun resultat."); return
    out = os.path.abspath(args.out_dir); os.makedirs(out, exist_ok=True)

    # console
    hdr = f"{'detector':>15} | {'AI TPR':>7} {'(brand)':>8} | {'Real TPR':>8} {'(brand)':>8} | {'Benign FPR':>10}"
    print(hdr); print("-"*len(hdr))
    for r in rows:
        print(f"{r['technique']:>15} | {pct(r.get('ai_phish_tpr')):>7} {pct(r.get('ai_phish_brand')):>8} | "
              f"{pct(r.get('real_phish_tpr')):>8} {pct(r.get('real_phish_brand')):>8} | "
              f"{pct(r.get('benign_fpr')):>10}")

    # CSV
    fields = ["technique", "ai_phish_n", "ai_phish_tpr", "ai_phish_tpr_ok", "ai_phish_brand",
              "real_phish_n", "real_phish_tpr", "real_phish_tpr_ok", "real_phish_brand",
              "benign_n", "benign_fpr", "missing"]
    with open(os.path.join(out, "eval3_summary.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items() if k in fields})
    print(f"\nEcrit : {os.path.join(out, 'eval3_summary.csv')}")

    if args.plots == "yes":
        for pth in make_figures(rows, out):
            print("  " + pth)


if __name__ == "__main__":
    main()
