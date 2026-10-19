"""
Évaluation FPR. Accepte un jeu bénin seul (benign_v2) ou un jeu mixte
(bench_full) : les lignes expected_phishing=1 sont alors écartées.

Pour chaque détecteur : FPR globale + décomposée
  - in-targetlist  (pages de marque légitimes sur leur vrai domaine)
  - out-targetlist (pages légitimes sans marque connue)

Cette décomposition révèle la cause : les détecteurs sans porte de domaine
flaguent les in-targetlist (marque reconnue) ; un seuil cassé (VisualPhishNet)
flague aussi les out-targetlist.

Sorties : fpr_summary.csv + fig_fpr.pdf/png

Usage : python fpr_eval.py -labels=../data/benign_v2/labels.csv \
                           -results_dir=../data/benign_v2/results -out_dir=../data/benign_v2
"""
import os, csv, argparse

DISPLAY = {"phishpedia": "Phishpedia", "phishintention": "PhishIntention",
           "visualphishnet": "VisualPhishNet", "emd": "EMD", "phishzoo": "PhishZoo",
           "involution": "Involution", "vlm_claude": "VLM-Claude", "vlm_gpt": "VLM-GPT",
           "vlm_gemini": "VLM-Gemini", "vlm_grok": "VLM-Grok",
           "vlm_qwen": "VLM-Qwen-7B (local)"}
ORDER = ["phishpedia", "phishintention", "involution", "visualphishnet", "emd", "phishzoo",
         "vlm_claude", "vlm_gpt", "vlm_gemini", "vlm_grok", "vlm_qwen"]


def pct(x):
    return "-" if x is None else f"{100*x:.1f}%"


def sd(a, b):
    return (a / b) if b else None


def main():
    p = argparse.ArgumentParser()
    p.add_argument("-labels", required=True)
    p.add_argument("-results_dir", required=True)
    p.add_argument("-out_dir", required=True)
    p.add_argument("-plots", default="yes", choices=["yes", "no"])
    args = p.parse_args()

    # ne garder que les BENINS : le fichier de labels peut etre un jeu mixte
    # (bench_full), auquel cas compter toutes les lignes donnerait un "FPR"
    # qui inclut les vraies detections de phishing.
    all_rows = list(csv.DictReader(open(args.labels)))
    labels = {r["scr_path"]: r for r in all_rows
              if str(r.get("expected_phishing", "0")).strip() in ("0", "0.0", "")}
    n_skipped = len(all_rows) - len(labels)
    if n_skipped:
        print(f"[fpr_eval] jeu mixte : {n_skipped} lignes phishing ignorees, "
              f"{len(labels)} benins retenus\n")
    if not labels:
        raise SystemExit("Aucun echantillon benin (expected_phishing=0) dans " + args.labels)
    rd = os.path.abspath(args.results_dir)
    techs = [t for t in ORDER if os.path.exists(os.path.join(rd, f"{t}.csv"))]

    rows = []
    for t in techs:
        data = {r["scr_path"]: r for r in csv.DictReader(open(os.path.join(rd, f"{t}.csv")))}
        n = fp = n_in = fp_in = n_out = fp_out = miss = 0
        for scr, lb in labels.items():
            r = data.get(scr)
            if r is None:
                miss += 1; continue
            flagged = str(r.get("is_phishing", "")) == "1"
            in_tl = lb["brand"] != "Unknown"
            n += 1; fp += flagged
            if in_tl:
                n_in += 1; fp_in += flagged
            else:
                n_out += 1; fp_out += flagged
        rows.append({"tech": t, "fpr": sd(fp, n), "fpr_in": sd(fp_in, n_in),
                     "fpr_out": sd(fp_out, n_out), "n": n, "fp": fp,
                     "n_in": n_in, "fp_in": fp_in, "n_out": n_out, "fp_out": fp_out, "miss": miss})

    rows.sort(key=lambda r: (r["fpr"] if r["fpr"] is not None else 1))
    print(f"FPR ({len(labels)} bénins : "
          f"{sum(1 for l in labels.values() if l['brand']!='Unknown')} in-TL, "
          f"{sum(1 for l in labels.values() if l['brand']=='Unknown')} out-TL)\n")
    print(f"{'detector':>15} | {'FPR global':>10} | {'FPR in-TL':>16} | {'FPR out-TL':>16}")
    print("-"*66)
    for r in rows:
        s_in = f"{pct(r['fpr_in'])} ({r['fp_in']}/{r['n_in']})"
        s_out = f"{pct(r['fpr_out'])} ({r['fp_out']}/{r['n_out']})"
        print(f"{DISPLAY.get(r['tech'],r['tech']):>15} | {pct(r['fpr']):>10} | {s_in:>16} | {s_out:>16}")

    out = os.path.abspath(args.out_dir); os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "fpr_summary.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["detector", "fpr", "fp", "n", "fpr_in_targetlist", "fp_in", "n_in",
                    "fpr_out_targetlist", "fp_out", "n_out"])
        for r in rows:
            w.writerow([r["tech"], round(r["fpr"],4) if r["fpr"] is not None else "", r["fp"], r["n"],
                        round(r["fpr_in"],4) if r["fpr_in"] is not None else "", r["fp_in"], r["n_in"],
                        round(r["fpr_out"],4) if r["fpr_out"] is not None else "", r["fp_out"], r["n_out"]])
    print(f"\nEcrit: {os.path.join(out,'fpr_summary.csv')}")

    if args.plots == "yes":
        make_fig(rows, out)


def make_fig(rows, out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    plt.rcParams.update({"font.size": 11, "font.family": "sans-serif", "pdf.fonttype": 42, "ps.fonttype": 42})
    labels = [DISPLAY.get(r["tech"], r["tech"]) for r in rows]
    x = np.arange(len(rows)); w = 0.27
    fig, ax = plt.subplots(figsize=(1.5+0.95*len(rows), 4.4))
    b1 = ax.bar(x - w, [r["fpr"] or 0 for r in rows], w, color="#2b2b2b", edgecolor="#000",
                linewidth=0.5, label="Overall FPR")
    b2 = ax.bar(x, [r["fpr_in"] or 0 for r in rows], w, color="#7a7a7a", edgecolor="#000",
                linewidth=0.5, label="FPR on in-targetlist brands")
    b3 = ax.bar(x + w, [r["fpr_out"] or 0 for r in rows], w, color="#cfcfcf", edgecolor="#000",
                linewidth=0.5, hatch="////", label="FPR on out-of-targetlist pages")
    for bars in (b1, b2, b3):
        for b in bars:
            h = b.get_height()
            ax.text(b.get_x()+b.get_width()/2, h+0.015, f"{h*100:.0f}", ha="center", va="bottom", fontsize=7)
    ax.set_ylabel("False positive rate")
    ax.set_title("Benign false positive rate",
                 fontweight="bold", fontsize=11)
    ax.set_ylim(0, 1.15); ax.set_yticks(np.linspace(0, 1, 6))
    ax.set_yticklabels([f"{int(v*100)}%" for v in np.linspace(0, 1, 6)])
    ax.set_xticks(x); ax.set_xticklabels(labels, rotation=25, ha="right")
    ax.legend(frameon=False, fontsize=8.5, ncol=3, loc="upper center", bbox_to_anchor=(0.5, 1.13))
    ax.grid(axis="y", color="#e6e6e6"); ax.set_axisbelow(True)
    for s in ("top", "right"): ax.spines[s].set_visible(False)
    fig.tight_layout()
    fig.savefig(os.path.join(out, "fig_fpr.pdf"), bbox_inches="tight")
    fig.savefig(os.path.join(out, "fig_fpr.png"), bbox_inches="tight", dpi=150)
    plt.close(fig)
    print(f"  {os.path.join(out,'fig_fpr.pdf')}")


if __name__ == "__main__":
    main()
