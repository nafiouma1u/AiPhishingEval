"""
Tableau de synthese FINAL du benchmark + figure papier, calcules depuis
data/bench_full (rien n'est code en dur : relancer apres tout changement).

Par detecteur : TPR sur le phishing IA, TPR sur le phishing reel, FPR sur les
benins, et AUC (independante du seuil).

Sorties dans -out_dir :
  final_summary.csv   le tableau, colonne par colonne
  final_summary.md    le meme, en Markdown (a coller dans le papier)
  fig_final.pdf/.png  figure 2 panneaux

Choix de representation
-----------------------
- Barres HORIZONTALES : les noms de detecteurs sont longs ; l'horizontale evite
  des etiquettes inclinees illisibles.
- Lignes triees par AUC decroissante, ordre partage par les DEUX panneaux, pour
  qu'ils se lisent comme un seul objet.
- Palette : niveaux de gris + hachure, charte du projet (cf. paper_figures.py).
  C'est le cas "impression N&B / daltonisme total" ou la TEXTURE est l'encodage
  secondaire legitime. La hachure est reservee au FPR, la seule serie dont une
  valeur haute est MAUVAISE : la difference de nature se voit sans la couleur.
- Panneau 2 : AUC en points, avec la ligne de hasard a 0.50. Un detecteur SOUS
  cette ligne a un score anti-correle.
- Jamais de double axe : les taux (%) et l'AUC sont deux panneaux distincts.

Usage :
  python final_summary.py                       # -> data/bench_full/
  python final_summary.py -out_dir=../slides
"""
import os
import csv
import bisect
import argparse

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)

DARK, MID, LIGHT = "#2b2b2b", "#8a8a8a", "#d5d5d5"
EDGE, INK, MUTED, GRID = "#000000", "#000000", "#5a5a5a", "#e6e6e6"

DISPLAY = {"phishpedia": "Phishpedia", "phishintention": "PhishIntention",
           "visualphishnet": "VisualPhishNet", "emd": "EMD", "phishzoo": "PhishZoo",
           "involution": "Involution",
           "vlm_claude": "VLM-Claude", "vlm_gpt": "VLM-GPT",
           "vlm_gemini": "VLM-Gemini", "vlm_grok": "VLM-Grok",
           "vlm_qwen": "VLM-Qwen-7B (local)"}
AI_GROUPS = {"ai_claude", "ai_gpt", "ai_gemini", "ai_grok"}
LOWER_IS_PHISHING = {"visualphishnet"}
# AUC peu fiable : raw_score absent sur la plupart des benins (sortie CRP precoce)
AUC_CAVEAT = {"phishintention"}


def auc(pos, neg):
    if not pos or not neg:
        return None
    ns = sorted(neg)
    return sum((bisect.bisect_left(ns, x) + bisect.bisect_right(ns, x)) / 2
               for x in pos) / (len(pos) * len(neg))


def collect(labels, results_dir):
    out = []
    for det in DISPLAY:
        path = os.path.join(results_dir, f"{det}.csv")
        if not os.path.exists(path):
            continue
        rows = {r["scr_path"]: r for r in csv.DictReader(open(path))}
        ai = [0, 0]; real = [0, 0]; ben = [0, 0]; P = []; N = []
        for scr, lb in labels.items():
            r = rows.get(scr)
            if r is None:
                continue
            flag = str(r.get("is_phishing", "")) == "1"
            g = lb["group"]
            bucket = ai if g in AI_GROUPS else (real if g == "real_phish" else ben)
            bucket[0] += flag; bucket[1] += 1
            s = r.get("raw_score", "")
            if s not in ("", "None", None):
                v = float(s)
                if det in LOWER_IS_PHISHING:
                    v = -v
                (P if lb["expected_phishing"] == "1" else N).append(v)
        out.append({
            "det": det, "name": DISPLAY[det],
            "tpr_ai": ai[0] / ai[1] if ai[1] else None,
            "tpr_real": real[0] / real[1] if real[1] else None,
            "fpr": ben[0] / ben[1] if ben[1] else None,
            "auc": auc(P, N), "n_pos": len(P), "n_neg": len(N),
            "ai": ai, "real": real, "ben": ben,
        })
    out.sort(key=lambda r: (r["auc"] is None, -(r["auc"] or 0)))
    return out


def write_tables(rows, out_dir):
    with open(os.path.join(out_dir, "final_summary.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["detector", "tpr_ai", "tpr_real", "fpr_benign", "auc",
                    "n_ai", "n_real", "n_benign", "auc_n_pos", "auc_n_neg", "auc_caveat"])
        for r in rows:
            w.writerow([r["name"],
                        round(r["tpr_ai"], 4), round(r["tpr_real"], 4), round(r["fpr"], 4),
                        round(r["auc"], 4) if r["auc"] is not None else "",
                        r["ai"][1], r["real"][1], r["ben"][1], r["n_pos"], r["n_neg"],
                        "AUC peu fiable (peu de negatifs notes)" if r["det"] in AUC_CAVEAT else ""])
    with open(os.path.join(out_dir, "final_summary.md"), "w") as f:
        f.write("| détecteur | TPR IA | TPR réel | FPR bénin | AUC |\n|---|---|---|---|---|\n")
        for r in rows:
            a = f"{r['auc']:.3f}" if r["auc"] is not None else "—"
            if r["det"] in AUC_CAVEAT:
                a += " *"
            f.write(f"| {r['name']} | {r['tpr_ai']:.0%} | {r['tpr_real']:.0%} | "
                    f"{r['fpr']:.1%} | {a} |\n")
        f.write("\n\\* AUC calculée sur peu de négatifs notés "
                "(sortie CRP précoce) — à interpréter avec prudence.\n")


def make_fig(rows, out_dir, png=True):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    plt.rcParams.update({"font.size": 10, "font.family": "sans-serif",
                         "axes.edgecolor": "#444444", "axes.linewidth": 0.8,
                         "pdf.fonttype": 42, "ps.fonttype": 42})

    n = len(rows)
    y = np.arange(n)[::-1]          # meilleur en haut
    bh = 0.26                        # hauteur d'une barre
    fig, (ax, ax2) = plt.subplots(
        1, 2, figsize=(11.0, 0.62 * n + 2.0),
        gridspec_kw={"width_ratios": [3.15, 1.0], "wspace": 0.06})

    series = [("TPR — AI phishing", [r["tpr_ai"] for r in rows], DARK, None),
              ("TPR — real phishing", [r["tpr_real"] for r in rows], MID, None),
              ("FPR — benign (lower is better)", [r["fpr"] for r in rows], LIGHT, "////")]
    for k, (lab, vals, col, hatch) in enumerate(series):
        off = (1 - k) * bh
        b = ax.barh(y + off, vals, bh, color=col, edgecolor=EDGE,
                    linewidth=0.6, hatch=hatch, label=lab)
        for rect, v in zip(b, vals):
            ax.text(v + 0.012, rect.get_y() + rect.get_height() / 2,
                    f"{v*100:.1f}" if k == 2 else f"{v*100:.0f}",
                    va="center", ha="left", fontsize=7.6, color=MUTED)

    ax.set_yticks(y)
    ax.set_yticklabels([r["name"] for r in rows], fontsize=9.5)
    ax.set_xlim(0, 1.10)
    ax.set_xticks(np.linspace(0, 1, 6))
    ax.set_xticklabels([f"{int(v*100)}%" for v in np.linspace(0, 1, 6)])
    ax.set_xlabel("Rate", fontsize=9.5)
    ax.grid(axis="x", color=GRID, linewidth=0.7)
    ax.set_axisbelow(True)
    ax.set_ylim(-0.6, n - 0.4)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.tick_params(axis="y", length=0)
    ax.legend(frameon=False, fontsize=8.6, loc="lower center",
              bbox_to_anchor=(0.5, 1.005), ncol=3, handlelength=1.6)

    # ---- panneau 2 : AUC, meme ordre de lignes ----
    ax2.axvline(0.5, color="#9a9a9a", linewidth=1.0, linestyle=(0, (4, 3)), zorder=1)
    ax2.text(0.5, n - 0.15, "chance", fontsize=7.6, color=MUTED,
             ha="center", va="bottom")
    for r, yy in zip(rows, y):
        if r["auc"] is None:
            continue
        weak = r["det"] in AUC_CAVEAT
        ax2.plot([0.5, r["auc"]], [yy, yy], color="#b8b8b8", linewidth=1.0, zorder=2)
        ax2.scatter([r["auc"]], [yy], s=52, zorder=3, marker="o",
                    facecolor="white" if weak else DARK,
                    edgecolor=EDGE, linewidth=1.0)
        # etiquette du cote oppose au segment vers 0.5, pour ne croiser ni le
        # marqueur ni le connecteur
        right = r["auc"] >= 0.5
        ax2.text(r["auc"] + (0.045 if right else -0.045), yy,
                 f"{r['auc']:.3f}" + (" *" if weak else ""),
                 va="center", ha="left" if right else "right",
                 fontsize=7.6, color=MUTED)
    ax2.set_yticks(y); ax2.set_yticklabels([])
    ax2.set_ylim(-0.6, n - 0.4)
    ax2.set_xlim(0.16, 1.20)
    ax2.set_xticks([0.3, 0.5, 0.7, 0.9])
    ax2.set_xlabel("AUC (threshold-free)", fontsize=9.5)
    ax2.grid(axis="x", color=GRID, linewidth=0.7)
    ax2.set_axisbelow(True)
    for s in ("top", "right", "left"):
        ax2.spines[s].set_visible(False)
    ax2.tick_params(axis="y", length=0)

    fig.suptitle("Detector performance on bench_full "
                 "(199 AI phishing, 297 real phishing, 200 benign)",
                 fontsize=11.5, fontweight="bold", y=0.995)
    fig.text(0.008, 0.012,
             "Thresholds are the original ones (Phishpedia/PhishIntention 0.83, "
             "VisualPhishNet 1.0, PhishZoo 40, EMD 0.94, Involution 0.7).   "
             "PhishZoo runs with the corrected SIFT normalisation "
             "(min_logo_kp=20, min_match_kp=4, Lowe ratio 0.8).   "
             "* AUC on few scored negatives — interpret with caution.",
             fontsize=7.4, color=MUTED, ha="left")
    fig.subplots_adjust(left=0.135, right=0.985, top=0.905, bottom=0.075)
    fig.savefig(os.path.join(out_dir, "fig_final.pdf"), bbox_inches="tight")
    if png:
        fig.savefig(os.path.join(out_dir, "fig_final.png"), bbox_inches="tight", dpi=200)
    plt.close(fig)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("-labels", default=os.path.join(REPO, "data/bench_full/labels.csv"))
    p.add_argument("-results_dir", default=os.path.join(REPO, "data/bench_full/results"))
    p.add_argument("-out_dir", default=os.path.join(REPO, "data/bench_full"))
    p.add_argument("-png", default="yes", choices=["yes", "no"])
    p.add_argument("-fig", default="yes", choices=["yes", "no"],
                   help="-fig=no ne produit que les tableaux CSV/MD "
                        "(pas de dependance matplotlib ; utilise par la CI)")
    args = p.parse_args()

    labels = {r["scr_path"]: r for r in csv.DictReader(open(args.labels))}
    rows = collect(labels, os.path.abspath(args.results_dir))
    out = os.path.abspath(args.out_dir)
    os.makedirs(out, exist_ok=True)
    write_tables(rows, out)

    w = max(len(r["name"]) for r in rows)
    print(f"{'détecteur':>{w}} | {'TPR IA':>7} | {'TPR réel':>8} | {'FPR bénin':>9} | {'AUC':>6}")
    print("-" * (w + 42))
    for r in rows:
        a = f"{r['auc']:.3f}" if r["auc"] is not None else "—"
        print(f"{r['name']:>{w}} | {r['tpr_ai']:7.0%} | {r['tpr_real']:8.0%} | "
              f"{r['fpr']:9.0%} | {a:>6}" + ("  *" if r["det"] in AUC_CAVEAT else ""))
    if args.fig == "yes":
        make_fig(rows, out, png=(args.png == "yes"))
        print(f"\nEcrit dans {out} : final_summary.csv, final_summary.md, "
              f"fig_final.pdf/.png")
    else:
        print(f"\nEcrit dans {out} : final_summary.csv, final_summary.md")


if __name__ == "__main__":
    main()
