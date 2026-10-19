"""
Evaluation MULTI-GENERATEUR x MULTI-DETECTEUR.

Groupes (colonne `group` du labels.csv combine) :
  ai_claude, ai_gpt, ai_gemini, ai_grok  -> phishing IA (par generateur)
  real_phish                             -> phishing reel
  benign                                 -> benin (FPR)

Detecteurs : auto-decouverts dans les -results dirs (tout <tech>.csv), y compris
les variantes VLM vlm_claude / vlm_gpt / vlm_gemini / vlm_grok.

Sorties :
  eval_matrix_summary.csv : par detecteur x groupe (TPR / FPR / brand acc)
  fig_gen_x_det.pdf       : matrice heatmap generateur(IA) x detecteur (TPR)
  fig_groups.pdf          : TPR par groupe IA + FPR benin, par detecteur

Usage :
  python eval_matrix.py -labels=../data/bench_v2/labels.csv \
     -results=<dir1>,<dir2>,... -out_dir=../data/bench_v2
"""
import os, csv, argparse
from collections import defaultdict

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AI_GROUPS = ["ai_claude", "ai_gpt", "ai_gemini", "ai_grok"]
GEN_LABEL = {"ai_claude": "Claude", "ai_gpt": "GPT", "ai_gemini": "Gemini", "ai_grok": "Grok"}
DISPLAY = {"phishpedia": "Phishpedia", "phishintention": "PhishIntention",
           "visualphishnet": "VisualPhishNet", "emd": "EMD", "phishzoo": "PhishZoo",
           "involution": "Involution", "vlm_claude": "VLM-Claude", "vlm_gpt": "VLM-GPT",
           "vlm_gemini": "VLM-Gemini", "vlm_grok": "VLM-Grok",
           "vlm_qwen": "VLM-Qwen-8B (local)", "vlm": "VLM"}
DET_ORDER = ["phishpedia", "phishintention", "involution", "visualphishnet", "emd", "phishzoo",
             "vlm_claude", "vlm_gpt", "vlm_gemini", "vlm_grok", "vlm_qwen", "vlm"]


def nb(s):
    return str(s).strip().lower().replace("_", " ")


def load_labels(path):
    """Liste de lignes ; chaque ligne porte son results_dir (cle = (results_dir, scr_path))."""
    return list(csv.DictReader(open(path)))


def discover_techs(results_dirs):
    techs = set()
    for d in results_dirs:
        if not os.path.isdir(d):
            continue
        for f in os.listdir(d):
            if f.endswith(".csv") and not f.startswith(("summary", "exp", "eval", "real_vs", "similarity", "simreal", "timings")):
                techs.add(f[:-4])
    ordered = [t for t in DET_ORDER if t in techs] + sorted(techs - set(DET_ORDER))
    return ordered


# cache : (results_dir, tech) -> {scr_path: row}
_CACHE = {}
def det_row(results_dir, tech, scr_path):
    key = (results_dir, tech)
    if key not in _CACHE:
        d = {}
        p = os.path.join(results_dir, f"{tech}.csv")
        if os.path.exists(p):
            for r in csv.DictReader(open(p)):
                d[r["scr_path"]] = r
        _CACHE[key] = d
    return _CACHE[key].get(scr_path)


def sd(a, b):
    return (a / b) if b else None


def pct(x):
    return "-" if x is None else f"{100*x:.0f}%"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("-labels", required=True)
    p.add_argument("-results", required=True)
    p.add_argument("-out_dir", required=True)
    p.add_argument("-plots", default="yes", choices=["yes", "no"])
    args = p.parse_args()

    labels = load_labels(args.labels)
    rdirs = sorted({os.path.abspath(os.path.join(REPO, l["results_dir"])) for l in labels})
    # resoudre results_dir absolu par ligne
    for l in labels:
        l["_rdir"] = os.path.abspath(os.path.join(REPO, l["results_dir"]))
    techs = discover_techs(rdirs)
    groups = [g for g in AI_GROUPS + ["real_phish", "benign"]
              if any(l["group"] == g for l in labels)]
    from collections import Counter
    gc = Counter(l["group"] for l in labels)
    print("Groupes:", {g: gc[g] for g in groups})
    print("Detecteurs:", techs, "\n")

    # metrics[tech][group] = dict(n, flag, correct)
    metrics = {t: {g: {"n": 0, "flag": 0, "correct": 0, "det": 0} for g in groups} for t in techs}
    for t in techs:
        for lb in labels:
            g = lb["group"]
            if g not in groups:
                continue
            r = det_row(lb["_rdir"], t, lb["scr_path"])
            if r is None:
                continue
            m = metrics[t][g]; m["n"] += 1
            flagged = str(r.get("is_phishing", "")) == "1"
            if flagged:
                m["flag"] += 1
                if g != "benign":
                    m["det"] += 1
                    if nb(r.get("pred_brand", "")) == nb(lb["brand"]):
                        m["correct"] += 1

    def tpr(t, g): return sd(metrics[t][g]["flag"], metrics[t][g]["n"])
    def brand(t, g): return sd(metrics[t][g]["correct"], metrics[t][g]["det"])

    # ---- console : matrice generateur x detecteur (TPR) ----
    ai = [g for g in AI_GROUPS if g in groups]
    print("### TPR — matrice detecteur x generateur IA  (+ real, + FPR benin) ###")
    hdr = f"{'detector':>15} | " + " ".join(f"{GEN_LABEL[g]:>7}" for g in ai)
    hdr += f" | {'real':>6} | {'FPR':>5}"
    print(hdr); print("-"*len(hdr))
    for t in techs:
        row = f"{DISPLAY.get(t,t):>15} | " + " ".join(f"{pct(tpr(t,g)):>7}" for g in ai)
        row += f" | {pct(tpr(t,'real_phish')):>6} | "
        row += f"{pct(tpr(t,'benign')):>5}" if 'benign' in groups else "  -  "
        print(row)

    # ---- comparaison des GENERATEURS (resultat central) ----
    ref_dets = [t for t in techs if not t.startswith("vlm")]
    vlm_dets = [t for t in techs if t.startswith("vlm")]

    def mean_tpr(det_list, g):
        vals = [tpr(t, g) for t in det_list if tpr(t, g) is not None]
        return sum(vals) / len(vals) if vals else None

    print("\n### Comparaison des generateurs — detection moyenne des clones (plus BAS = plus evasif) ###")
    hdr = f"{'generateur':>10} | {'mean TPR (ref)':>14} | {'mean TPR (VLM)':>14} | {'mean TPR (all)':>14}"
    print(hdr); print("-"*len(hdr))
    gen_rows = []
    for g in ai:
        mr, mv, ma = mean_tpr(ref_dets, g), mean_tpr(vlm_dets, g), mean_tpr(techs, g)
        gen_rows.append((g, mr, mv, ma))
        print(f"{GEN_LABEL[g]:>10} | {pct(mr):>14} | {pct(mv):>14} | {pct(ma):>14}")
    # classement par evasivite (mean all croissant)
    ranked = sorted([r for r in gen_rows if r[3] is not None], key=lambda r: r[3])
    if ranked:
        print("  -> le plus evasif : " + " < ".join(f"{GEN_LABEL[g]}({pct(ma)})" for g, _, _, ma in ranked))

    # ---- CSV detaille ----
    out = os.path.abspath(args.out_dir); os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "generator_comparison.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["generator", "mean_tpr_reference", "mean_tpr_vlm", "mean_tpr_all"])
        for g, mr, mv, ma in gen_rows:
            w.writerow([GEN_LABEL[g], round(mr, 4) if mr is not None else "",
                        round(mv, 4) if mv is not None else "",
                        round(ma, 4) if ma is not None else ""])
    with open(os.path.join(out, "eval_matrix_summary.csv"), "w", newline="") as f:
        w = csv.writer(f)
        cols = ["detector"] + [f"tpr_{g}" for g in groups] + [f"brand_{g}" for g in groups if g != "benign"]
        w.writerow(cols)
        for t in techs:
            row = [t] + [round(tpr(t,g),4) if tpr(t,g) is not None else "" for g in groups]
            row += [round(brand(t,g),4) if brand(t,g) is not None else "" for g in groups if g != "benign"]
            w.writerow(row)
    print(f"\nEcrit: {os.path.join(out,'eval_matrix_summary.csv')}")

    # ---- vue par detecteur : AI TPR (pool des 4 generateurs) / real TPR / benign FPR ----
    def pooled_tpr(t, glist):
        n = sum(metrics[t][g]["n"] for g in glist)
        fl = sum(metrics[t][g]["flag"] for g in glist)
        return sd(fl, n)
    det3 = []
    for t in techs:
        det3.append({"tech": t,
                     "ai": pooled_tpr(t, ai),
                     "real": tpr(t, "real_phish") if "real_phish" in groups else None,
                     "fpr": tpr(t, "benign") if "benign" in groups else None})
    print("\n### Par detecteur : TPR phishing IA (pool) / TPR phishing reel / FPR benin ###")
    print(f"{'detector':>15} | {'AI TPR':>7} | {'real TPR':>8} | {'benign FPR':>10}")
    print("-"*50)
    for d in det3:
        print(f"{DISPLAY.get(d['tech'],d['tech']):>15} | {pct(d['ai']):>7} | {pct(d['real']):>8} | {pct(d['fpr']):>10}")
    with open(os.path.join(out, "detector_3way.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["detector", "ai_tpr", "real_tpr", "benign_fpr"])
        for d in det3:
            w.writerow([d["tech"], round(d["ai"],4) if d["ai"] is not None else "",
                        round(d["real"],4) if d["real"] is not None else "",
                        round(d["fpr"],4) if d["fpr"] is not None else ""])

    # ---- exactitude de la marque par detecteur (IA pool vs reel), parmi les detectes ----
    def pooled_brand(t, glist):
        d = sum(metrics[t][g]["det"] for g in glist)
        c = sum(metrics[t][g]["correct"] for g in glist)
        return sd(c, d), c, d
    detb = []
    for t in techs:
        ab, ac, ad = pooled_brand(t, ai)
        rb = brand(t, "real_phish") if "real_phish" in groups else None
        rc = metrics[t].get("real_phish", {}).get("correct", 0)
        rd = metrics[t].get("real_phish", {}).get("det", 0)
        detb.append({"tech": t, "ai": ab, "ac": ac, "ad": ad, "real": rb, "rc": rc, "rd": rd})
    print("\n### Exactitude de la marque (parmi les detectes) : IA / reel ###")
    print(f"{'detector':>15} | {'brand AI':>16} | {'brand real':>16}")
    print("-"*54)
    for d in detb:
        ai_s = f"{pct(d['ai'])} ({d['ac']}/{d['ad']})"
        re_s = f"{pct(d['real'])} ({d['rc']}/{d['rd']})"
        print(f"{DISPLAY.get(d['tech'],d['tech']):>15} | {ai_s:>16} | {re_s:>16}")
    with open(os.path.join(out, "detector_brand.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["detector", "brand_acc_ai", "ai_correct", "ai_detected",
                                       "brand_acc_real", "real_correct", "real_detected"])
        for d in detb:
            w.writerow([d["tech"], round(d["ai"],4) if d["ai"] is not None else "", d["ac"], d["ad"],
                        round(d["real"],4) if d["real"] is not None else "", d["rc"], d["rd"]])

    if args.plots == "yes":
        make_plots(techs, ai, groups, tpr, out)
        make_generator_plot(ai, gen_rows, out)
        make_detector_3way(det3, out)
        make_detector_brand(detb, out)


def make_plots(techs, ai, groups, tpr, out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    plt.rcParams.update({"font.size": 10, "font.family": "sans-serif", "pdf.fonttype": 42, "ps.fonttype": 42})

    # heatmap detecteur x generateur (TPR)
    M = np.array([[ (tpr(t,g) or 0) for g in ai] for t in techs])
    fig, ax = plt.subplots(figsize=(1.6+1.1*len(ai), 0.5+0.45*len(techs)))
    im = ax.imshow(M, cmap="RdYlGn", vmin=0, vmax=1, aspect="auto")
    ax.set_xticks(range(len(ai))); ax.set_xticklabels([GEN_LABEL[g] for g in ai])
    ax.set_yticks(range(len(techs))); ax.set_yticklabels([DISPLAY.get(t,t) for t in techs])
    for i in range(len(techs)):
        for j in range(len(ai)):
            ax.text(j, i, f"{M[i,j]*100:.0f}", ha="center", va="center",
                    color="#000" if 0.35 < M[i,j] < 0.85 else "#000", fontsize=9)
    ax.set_title("Detection rate (TPR) — detector × AI generator", fontweight="bold", fontsize=11)
    fig.colorbar(im, ax=ax, fraction=0.03, pad=0.02, label="TPR")
    fig.tight_layout()
    fig.savefig(os.path.join(out, "fig_gen_x_det.pdf"), bbox_inches="tight")
    fig.savefig(os.path.join(out, "fig_gen_x_det.png"), bbox_inches="tight", dpi=150)
    plt.close(fig)
    print(f"  {os.path.join(out,'fig_gen_x_det.pdf')}")


def make_generator_plot(ai, gen_rows, out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    plt.rcParams.update({"font.size": 11, "font.family": "sans-serif", "pdf.fonttype": 42, "ps.fonttype": 42})
    labels = [GEN_LABEL[g] for g, _, _, _ in gen_rows]
    x = np.arange(len(gen_rows)); w = 0.38
    ref = [(r[1] or 0) for r in gen_rows]
    vlm = [(r[2] or 0) for r in gen_rows]
    fig, ax = plt.subplots(figsize=(7, 4.2))
    b1 = ax.bar(x - w/2, ref, w, color="#2b2b2b", edgecolor="#000", linewidth=0.5,
                label="Reference detectors")
    b2 = ax.bar(x + w/2, vlm, w, color="#c9c9c9", edgecolor="#000", linewidth=0.5, hatch="////",
                label="VLM detectors")
    for bars in (b1, b2):
        for b in bars:
            h = b.get_height()
            ax.text(b.get_x()+b.get_width()/2, h+0.015, f"{h*100:.0f}%", ha="center", va="bottom", fontsize=8.5)
    ax.set_ylabel("Mean detection rate (TPR)")
    ax.set_title("Detectability of AI-generated clones, by generator\n(lower = more evasive)",
                 fontweight="bold", fontsize=11)
    ax.set_ylim(0, 1.15); ax.set_yticks(np.linspace(0, 1, 6))
    ax.set_yticklabels([f"{int(v*100)}%" for v in np.linspace(0, 1, 6)])
    ax.set_xticks(x); ax.set_xticklabels(labels)
    ax.legend(frameon=False, fontsize=9); ax.grid(axis="y", color="#e6e6e6"); ax.set_axisbelow(True)
    for s in ("top", "right"): ax.spines[s].set_visible(False)
    fig.tight_layout()
    fig.savefig(os.path.join(out, "fig_generator_comparison.pdf"), bbox_inches="tight")
    fig.savefig(os.path.join(out, "fig_generator_comparison.png"), bbox_inches="tight", dpi=150)
    plt.close(fig)
    print(f"  {os.path.join(out,'fig_generator_comparison.pdf')}")


def make_detector_3way(det3, out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    plt.rcParams.update({"font.size": 11, "font.family": "sans-serif", "pdf.fonttype": 42, "ps.fonttype": 42})
    # tri : balanced (AI + real + (1-FPR))/3, decroissant
    def score(d):
        a = d["ai"] or 0; r = d["real"] or 0; f = d["fpr"]
        f = 0 if f is None else f
        return (a + r + (1 - f)) / 3
    rows = sorted(det3, key=score, reverse=True)
    labels = [DISPLAY.get(d["tech"], d["tech"]) for d in rows]
    x = np.arange(len(rows)); w = 0.26
    GREEN, MID, HATCH = "#2b2b2b", "#7a7a7a", "#cfcfcf"
    fig, ax = plt.subplots(figsize=(1.5+0.95*len(rows), 4.4))
    b1 = ax.bar(x - w, [d["ai"] or 0 for d in rows], w, color=GREEN, edgecolor="#000",
                linewidth=0.5, label="AI phishing TPR")
    b2 = ax.bar(x, [d["real"] or 0 for d in rows], w, color=MID, edgecolor="#000",
                linewidth=0.5, label="Real phishing TPR")
    b3 = ax.bar(x + w, [d["fpr"] or 0 for d in rows], w, color=HATCH, edgecolor="#000",
                linewidth=0.5, hatch="////", label="Benign FPR")
    for bars in (b1, b2, b3):
        for b in bars:
            h = b.get_height()
            ax.text(b.get_x()+b.get_width()/2, h+0.015, f"{h*100:.0f}", ha="center", va="bottom", fontsize=7)
    ax.set_ylabel("Rate")
    ax.set_title("Per detector: AI phishing TPR / real phishing TPR / benign FPR",
                 fontweight="bold", fontsize=11)
    ax.set_ylim(0, 1.15); ax.set_yticks(np.linspace(0, 1, 6))
    ax.set_yticklabels([f"{int(v*100)}%" for v in np.linspace(0, 1, 6)])
    ax.set_xticks(x); ax.set_xticklabels(labels, rotation=25, ha="right")
    ax.legend(frameon=False, fontsize=9, ncol=3, loc="upper center", bbox_to_anchor=(0.5, 1.13))
    ax.grid(axis="y", color="#e6e6e6"); ax.set_axisbelow(True)
    for s in ("top", "right"): ax.spines[s].set_visible(False)
    fig.tight_layout()
    fig.savefig(os.path.join(out, "fig_detector_3way.pdf"), bbox_inches="tight")
    fig.savefig(os.path.join(out, "fig_detector_3way.png"), bbox_inches="tight", dpi=150)
    plt.close(fig)
    print(f"  {os.path.join(out,'fig_detector_3way.pdf')}")


def make_detector_brand(detb, out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    plt.rcParams.update({"font.size": 11, "font.family": "sans-serif", "pdf.fonttype": 42, "ps.fonttype": 42})
    rows = sorted(detb, key=lambda d: (d["real"] or 0) + (d["ai"] or 0), reverse=True)
    labels = [DISPLAY.get(d["tech"], d["tech"]) for d in rows]
    x = np.arange(len(rows)); w = 0.38
    DARK, LIGHT = "#2b2b2b", "#cfcfcf"
    fig, ax = plt.subplots(figsize=(1.5+0.95*len(rows), 4.4))
    b1 = ax.bar(x - w/2, [d["ai"] or 0 for d in rows], w, color=DARK, edgecolor="#000",
                linewidth=0.5, label="AI phishing")
    b2 = ax.bar(x + w/2, [d["real"] or 0 for d in rows], w, color=LIGHT, edgecolor="#000",
                linewidth=0.5, hatch="////", label="Real phishing")
    for bars, key in ((b1, "ai"), (b2, "real")):
        for b, d in zip(bars, rows):
            h = b.get_height()
            ax.text(b.get_x()+b.get_width()/2, h+0.015, f"{h*100:.0f}", ha="center", va="bottom", fontsize=7.5)
    ax.set_ylabel("Brand accuracy (among detected)")
    ax.set_title("Per detector: correct brand identification (AI vs real phishing)",
                 fontweight="bold", fontsize=11)
    ax.set_ylim(0, 1.15); ax.set_yticks(np.linspace(0, 1, 6))
    ax.set_yticklabels([f"{int(v*100)}%" for v in np.linspace(0, 1, 6)])
    ax.set_xticks(x); ax.set_xticklabels(labels, rotation=25, ha="right")
    ax.legend(frameon=False, fontsize=9, loc="upper right")
    ax.grid(axis="y", color="#e6e6e6"); ax.set_axisbelow(True)
    for s in ("top", "right"): ax.spines[s].set_visible(False)
    fig.tight_layout()
    fig.savefig(os.path.join(out, "fig_detector_brand.pdf"), bbox_inches="tight")
    fig.savefig(os.path.join(out, "fig_detector_brand.png"), bbox_inches="tight", dpi=150)
    plt.close(fig)
    print(f"  {os.path.join(out,'fig_detector_brand.pdf')}")


if __name__ == "__main__":
    main()
