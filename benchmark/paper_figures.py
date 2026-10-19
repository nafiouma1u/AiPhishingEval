"""
Figures format PAPIER a partir de exp1_summary.csv : une figure par fichier,
en ANGLAIS, PALETTE MINIMALE (niveaux de gris + hachures pour distinguer 2
series, sur-imprimable et colorblind-safe), export PDF vectoriel (+ PNG optionnel
pour apercu).

Deux modes, detectes automatiquement :
  - phishing-only (colonne FPR vide) : detection, brand accuracy, confidence.
  - avec negatifs (FPR present)      : detection vs FPR, ROC, brand, confidence.

Usage :
  python paper_figures.py -summary_csv=../data/realphish_intl/results/exp1_summary.csv \
      -out_dir=../data/realphish_intl/figures [-exclude=phishzoo,emd] [-png=yes]
"""
import os
import csv
import argparse

# palette minimale (impression N&B) : 2 gris + hachure ; accent unique optionnel
DARK = "#2b2b2b"
LIGHT = "#c9c9c9"
EDGE = "#000000"
INK = "#000000"
GRID = "#e6e6e6"

# noms d'affichage (papier)
DISPLAY = {
    "phishpedia": "Phishpedia", "phishintention": "PhishIntention",
    "visualphishnet": "VisualPhishNet", "emd": "EMD", "phishzoo": "PhishZoo",
    "involution": "Involution", "vlm": "VLM",
}


def fnum(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def load_summary(path, exclude):
    rows = []
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            if r["technique"] in exclude:
                continue
            rows.append(r)
    return rows


def _setup(plt):
    plt.rcParams.update({
        "font.size": 11, "font.family": "sans-serif",
        "axes.edgecolor": "#444444", "axes.linewidth": 0.8,
        "pdf.fonttype": 42, "ps.fonttype": 42,   # polices editables (exigence editeurs)
    })


def _style(ax, x, labels, np, ymax=1.15):
    ax.set_ylim(0, ymax)
    ax.set_yticks(np.linspace(0, 1, 6))
    ax.set_yticklabels([f"{int(v*100)}%" for v in np.linspace(0, 1, 6)])
    ax.set_xticks(x); ax.set_xticklabels(labels, rotation=22, ha="right")
    ax.grid(axis="y", color=GRID, linewidth=0.7); ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)


def _save(fig, out_dir, name, png):
    os.makedirs(out_dir, exist_ok=True)
    pdf = os.path.join(out_dir, name + ".pdf")
    fig.savefig(pdf, bbox_inches="tight")
    if png:
        fig.savefig(os.path.join(out_dir, name + ".png"), bbox_inches="tight", dpi=150)
    return pdf


def _labels_on(ax, bars, np, dy=0.015):
    for b in bars:
        h = b.get_height()
        ax.text(b.get_x() + b.get_width() / 2, h + dy, f"{h*100:.0f}%",
                ha="center", va="bottom", fontsize=8.5, color=INK)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("-summary_csv", required=True)
    p.add_argument("-out_dir", required=True)
    p.add_argument("-exclude", default="", help="techniques a exclure (csv)")
    p.add_argument("-png", default="yes", choices=["yes", "no"])
    p.add_argument("-width", type=float, default=6.4, help="largeur figure (pouces)")
    p.add_argument("-sort", default="tpr_ok", choices=["tpr_ok", "balanced", "auc"])
    args = p.parse_args()

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    _setup(plt)

    exclude = {t.strip() for t in args.exclude.split(",") if t.strip()}
    rows = load_summary(args.summary_csv, exclude)
    if not rows:
        print("Aucune technique a tracer."); return
    png = args.png == "yes"

    has_neg = any(fnum(r.get("FPR")) is not None for r in rows)
    keyf = {"tpr_ok": lambda r: fnum(r["TPR_correct"]) or -1,
            "balanced": lambda r: fnum(r["balanced_acc"]) or -1,
            "auc": lambda r: fnum(r["auc"]) or -1}[args.sort]
    rows.sort(key=keyf, reverse=True)
    labels = [DISPLAY.get(r["technique"], r["technique"]) for r in rows]
    x = np.arange(len(rows))
    W, H = args.width, 3.6
    w = 0.38
    written = []

    # ---- Fig 1 : detection (flag vs correct brand) ----
    fig, ax = plt.subplots(figsize=(W, H))
    b1 = ax.bar(x - w/2, [fnum(r["TPR"]) or 0 for r in rows], w,
                color=DARK, edgecolor=EDGE, linewidth=0.6, label="Flagged (alarm)")
    b2 = ax.bar(x + w/2, [fnum(r["TPR_correct"]) or 0 for r in rows], w,
                color=LIGHT, edgecolor=EDGE, linewidth=0.6, hatch="////",
                label="Correct brand")
    _labels_on(ax, b1, np); _labels_on(ax, b2, np)
    ax.set_ylabel("True positive rate")
    ax.legend(frameon=False, fontsize=9, loc="upper right")
    _style(ax, x, labels, np)
    written.append(_save(fig, args.out_dir, "fig_detection", png)); plt.close(fig)

    # ---- Fig 2 : brand accuracy among detected ----
    fig, ax = plt.subplots(figsize=(W, H))
    ba = [fnum(r["brand_acc_ai"]) or 0 for r in rows]
    bars = ax.bar(x, ba, 0.56, color=DARK, edgecolor=EDGE, linewidth=0.6)
    for i, r in enumerate(rows):
        bt = r.get("brand_total") or "0"
        if bt not in ("0", "", None):
            ax.text(x[i], ba[i] + 0.015, f"{ba[i]*100:.0f}%\n({r['brand_ok']}/{bt})",
                    ha="center", va="bottom", fontsize=8, color=INK)
    ax.set_ylabel("Brand accuracy (among detected)")
    _style(ax, x, labels, np)
    written.append(_save(fig, args.out_dir, "fig_brand_accuracy", png)); plt.close(fig)

    # ---- Fig 3 : mean phishing confidence ----
    fig, ax = plt.subplots(figsize=(W, H))
    if has_neg:
        b1 = ax.bar(x - w/2, [fnum(r["mean_conf_ai"]) or 0 for r in rows], w,
                    color=DARK, edgecolor=EDGE, linewidth=0.6, label="Phishing")
        b2 = ax.bar(x + w/2, [fnum(r["mean_conf_real"]) or 0 for r in rows], w,
                    color=LIGHT, edgecolor=EDGE, linewidth=0.6, hatch="////", label="Benign")
        _labels_on(ax, b1, np); _labels_on(ax, b2, np)
        ax.legend(frameon=False, fontsize=9, loc="upper right")
    else:
        b1 = ax.bar(x, [fnum(r["mean_conf_ai"]) or 0 for r in rows], 0.56,
                    color=DARK, edgecolor=EDGE, linewidth=0.6)
        _labels_on(ax, b1, np)
    ax.set_ylabel("Mean phishing confidence")
    _style(ax, x, labels, np)
    written.append(_save(fig, args.out_dir, "fig_confidence", png)); plt.close(fig)

    # ---- Fig 4 (negatifs) : ROC operating points ----
    if has_neg:
        fig, ax = plt.subplots(figsize=(W, W))
        ax.plot([0, 1], [0, 1], "--", color="#888888", lw=1, label="chance")
        placed = []
        for r in rows:
            fpr, tpr = fnum(r["FPR"]) or 0, fnum(r["TPR"]) or 0
            ax.scatter(fpr, tpr, s=70, color=DARK, edgecolor="white", linewidth=1.0, zorder=3)
            dx = -8 if fpr > 0.85 else 7
            base_dy = -13 if tpr > 0.9 else 6
            ha = "right" if fpr > 0.85 else "left"
            stack = sum(1 for (fx, fy) in placed if abs(fx-fpr) < 0.03 and abs(fy-tpr) < 0.03)
            dy = base_dy - 12*stack if base_dy < 0 else base_dy + 12*stack
            ax.annotate(DISPLAY.get(r["technique"], r["technique"]), (fpr, tpr),
                        xytext=(dx, dy), textcoords="offset points", fontsize=8.5, color=INK, ha=ha)
            placed.append((fpr, tpr))
        ax.scatter(0, 1, marker="*", s=150, color=INK, zorder=4)
        ax.annotate("ideal", (0, 1), xytext=(9, -2), textcoords="offset points", fontsize=8.5, color="#666666")
        ax.set_xlabel("False positive rate"); ax.set_ylabel("True positive rate")
        ax.set_xlim(-0.06, 1.06); ax.set_ylim(-0.04, 1.08)
        ax.grid(color=GRID, linewidth=0.7); ax.set_axisbelow(True)
        for s in ("top", "right"): ax.spines[s].set_visible(False)
        written.append(_save(fig, args.out_dir, "fig_roc", png)); plt.close(fig)

    print("Figures ecrites :")
    for w_ in written:
        print("  " + w_)


if __name__ == "__main__":
    main()
