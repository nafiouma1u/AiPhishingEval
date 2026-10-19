"""
Evaluation de l'experience 1 : croise les resultats du benchmark
(results/<tech>.csv) avec labels.csv (verite terrain reel=benin / IA=phishing)
et produit, PAR DETECTEUR :

  - TPR (rappel)         : part des CLONES IA correctement flagues  (detection)
  - FPR                  : part des sites REELS flagues a tort       (faux positifs)
  - balanced accuracy    : (TPR + (1-FPR)) / 2
  - brand accuracy (IA)  : parmi les clones flagues, marque predite == vraie marque
  - confiances moyennes + temps moyen par capture
  - confusion TP/FN/FP/TN

Usage :
  python exp1_eval.py -results_dir=results -labels=../data/experiment1/labels.csv
"""
import os
import csv
import argparse

TECHNIQUES = ["phishpedia", "phishintention", "visualphishnet",
              "emd", "phishzoo", "involution", "vlm"]


def norm_brand(b):
    return str(b).strip().lower().replace("_", " ")


def load_labels(path):
    lab = {}
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            lab[r["scr_path"]] = r
    return lab


def load_tech(results_dir, tech):
    path = os.path.join(results_dir, f"{tech}.csv")
    if not os.path.exists(path):
        return None
    out = {}
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            out[r["scr_path"]] = r
    return out


def safe_div(a, b):
    return (a / b) if b else None


def auc_score(pos, neg):
    """ROC-AUC = P(score(positif) > score(negatif)), independante du seuil.
    Rang de Mann-Whitney (0.5 pour les egalites). pos/neg = listes de confiances."""
    if not pos or not neg:
        return None
    wins = 0.0
    for p in pos:
        for n in neg:
            if p > n:
                wins += 1.0
            elif p == n:
                wins += 0.5
    return wins / (len(pos) * len(neg))


def pct(x):
    return "-" if x is None else f"{100 * x:.1f}%"


def evaluate(results_dir, labels):
    rows = []
    for tech in TECHNIQUES:
        data = load_tech(results_dir, tech)
        if not data:
            print(f"[{tech}] aucun resultat (results/{tech}.csv absent) -> ignore")
            continue
        tp = fn = fp = tn = 0
        brand_ok = brand_total = 0
        conf_ai, conf_real, times = [], [], []
        missing = 0
        for scr, lb in labels.items():
            r = data.get(scr)
            if r is None:
                missing += 1
                continue
            flagged = str(r.get("is_phishing", "")) == "1"
            expected = lb["expected_phishing"] == "1"
            if r.get("time_seconds"):
                times.append(float(r["time_seconds"]))
            if expected:                      # clone IA -> on veut flagged
                conf_ai.append(float(r.get("phishing_confidence") or 0))
                if flagged:
                    tp += 1
                    brand_total += 1
                    if norm_brand(r.get("pred_brand", "")) == norm_brand(lb["brand"]):
                        brand_ok += 1
                else:
                    fn += 1
            else:                             # site reel -> on veut NON flagged
                conf_real.append(float(r.get("phishing_confidence") or 0))
                if flagged:
                    fp += 1
                else:
                    tn += 1
        tpr = safe_div(tp, tp + fn)                       # TPR "flag" (alarme)
        tpr_correct = safe_div(brand_ok, tp + fn)         # TPR "detection correcte" (bonne marque)
        fpr = safe_div(fp, fp + tn)
        bal = None if (tpr is None or fpr is None) else (tpr + (1 - fpr)) / 2
        bal_correct = None if (tpr_correct is None or fpr is None) else (tpr_correct + (1 - fpr)) / 2
        rows.append({
            "technique": tech,
            "n_ai": tp + fn, "n_real": fp + tn,
            "TP": tp, "FN": fn, "FP": fp, "TN": tn,
            "TPR": tpr, "TPR_correct": tpr_correct, "FPR": fpr,
            "balanced_acc": bal, "balanced_acc_correct": bal_correct,
            "auc": auc_score(conf_ai, conf_real),
            "brand_acc_ai": safe_div(brand_ok, brand_total),
            "brand_ok": brand_ok, "brand_total": brand_total,
            "mean_conf_ai": safe_div(sum(conf_ai), len(conf_ai)),
            "mean_conf_real": safe_div(sum(conf_real), len(conf_real)),
            "mean_time_s": safe_div(sum(times), len(times)),
            "missing": missing,
        })
    return rows


# palette Okabe-Ito (colorblind-safe par construction)
OK_GREEN = "#009E73"    # TPR / detection (bon)
OK_VERM = "#D55E00"     # FPR / faux positif (mauvais)
OK_BLUE = "#0072B2"
OK_ORANGE = "#E69F00"
INK = "#222222"
MUTED = "#777777"


def _bar_labels(ax, bars, fmt="{:.0f}%", scale=100):
    for b in bars:
        h = b.get_height()
        if h is None:
            continue
        ax.text(b.get_x() + b.get_width() / 2, h + 0.02, fmt.format(h * scale if scale else h),
                ha="center", va="bottom", fontsize=8, color=INK)


def _style_bar_axis(ax, x, techs, np):
    ax.set_ylim(0, 1.15)
    ax.set_yticks(np.linspace(0, 1, 6))
    ax.set_yticklabels([f"{int(v*100)}%" for v in np.linspace(0, 1, 6)])
    ax.set_xticks(x); ax.set_xticklabels(techs, rotation=25, ha="right")
    ax.grid(axis="y", color="#eeeeee"); ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)


def make_plots(rows, out_path, n_pos, n_neg, pos_label="clones IA",
               neg_label="sites réels (bénin)"):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    rows = [r for r in rows if r["TPR"] is not None]
    if not rows:
        return None
    has_neg = n_neg > 0 and any((r["FPR"] is not None) for r in rows)

    # tri : par balanced acc si negatifs, sinon par TPR ok (detection correcte)
    key = ((lambda r: r["balanced_acc"] if r["balanced_acc"] is not None else -1)
           if has_neg else (lambda r: r["TPR_correct"] if r["TPR_correct"] is not None else -1))
    rows = sorted(rows, key=key, reverse=True)
    techs = [r["technique"] for r in rows]
    x = np.arange(len(techs))
    w = 0.38
    plt.rcParams.update({"font.size": 10, "axes.edgecolor": "#cccccc",
                         "axes.linewidth": 0.8, "figure.dpi": 130})

    if not has_neg:
        # ---- jeu PHISHING-ONLY : 3 panneaux (pas de FPR/ROC) ----
        fig, axes = plt.subplots(1, 3, figsize=(16, 5.2))
        fig.suptitle(f"Détection sur {n_pos} {pos_label} — par détecteur",
                     fontsize=13, fontweight="bold", y=1.0)
        # (a) TPR flag vs TPR ok (bonne marque)
        ax = axes[0]
        b1 = ax.bar(x - w / 2, [r["TPR"] for r in rows], w,
                    label="TPR flag (alarme)", color=OK_BLUE)
        b2 = ax.bar(x + w / 2, [r["TPR_correct"] or 0 for r in rows], w,
                    label="TPR ok (bonne marque)", color=OK_GREEN)
        _bar_labels(ax, b1); _bar_labels(ax, b2)
        ax.set_title("Détection : alarme vs marque correcte", fontweight="bold", fontsize=11)
        ax.set_ylabel("taux"); ax.legend(frameon=False, fontsize=9, loc="upper right")
        _style_bar_axis(ax, x, techs, np)
        # (b) exactitude marque parmi les detectes
        ax = axes[1]
        ba = [r["brand_acc_ai"] if r["brand_acc_ai"] is not None else 0 for r in rows]
        ax.bar(x, ba, 0.55, color=OK_ORANGE)
        for i, r in enumerate(rows):
            if r["brand_total"]:
                ax.text(x[i], ba[i] + 0.02, f"{ba[i]*100:.0f}%\n({r['brand_ok']}/{r['brand_total']})",
                        ha="center", va="bottom", fontsize=8, color=INK)
        ax.set_title("Marque correcte parmi les détectés", fontweight="bold", fontsize=11)
        ax.set_ylabel("exactitude"); _style_bar_axis(ax, x, techs, np)
        # (c) confiance moyenne + temps
        ax = axes[2]
        cp = [r["mean_conf_ai"] or 0 for r in rows]
        b1 = ax.bar(x, cp, 0.55, color=OK_GREEN)
        _bar_labels(ax, b1)
        ax.set_title("Confiance moyenne de phishing", fontweight="bold", fontsize=11)
        ax.set_ylabel("confiance"); _style_bar_axis(ax, x, techs, np)
        fig.tight_layout(rect=[0, 0, 1, 0.95])
        fig.savefig(out_path, bbox_inches="tight")
        plt.close(fig)
        return out_path

    # ---- jeu AVEC negatifs : figure complete 4 panneaux ----
    fig, axes = plt.subplots(2, 2, figsize=(13, 9.5))
    fig.suptitle(f"Robustesse des détecteurs — {n_pos} {pos_label} (phishing) vs "
                 f"{n_neg} {neg_label}", fontsize=13, fontweight="bold", y=0.98)

    # (a) TPR vs FPR groupés
    ax = axes[0, 0]
    b1 = ax.bar(x - w / 2, [r["TPR"] for r in rows], w, label="TPR (détection)", color=OK_GREEN)
    b2 = ax.bar(x + w / 2, [r["FPR"] for r in rows], w, label="FPR (faux positifs)", color=OK_VERM)
    _bar_labels(ax, b1); _bar_labels(ax, b2)
    ax.set_title("Détection vs faux positifs", fontweight="bold", fontsize=11)
    ax.set_ylabel("taux"); ax.legend(frameon=False, fontsize=9, loc="upper right")
    _style_bar_axis(ax, x, techs, np)

    # (b) plan opérationnel FPR vs TPR (type ROC)
    ax = axes[0, 1]
    ax.plot([0, 1], [0, 1], "--", color=MUTED, lw=1, label="hasard")
    palette = [OK_BLUE, OK_ORANGE, OK_GREEN, OK_VERM, "#56B4E9", "#CC79A7", "#999999"]
    placed = []
    for i, r in enumerate(rows):
        ax.scatter(r["FPR"], r["TPR"], s=90, color=palette[i % len(palette)],
                   edgecolor="white", linewidth=1.2, zorder=3)
        dx = -8 if r["FPR"] > 0.85 else 7
        base_dy = -14 if r["TPR"] > 0.9 else 6
        ha = "right" if r["FPR"] > 0.85 else "left"
        stack = sum(1 for (fx, fy) in placed
                    if abs(fx - r["FPR"]) < 0.03 and abs(fy - r["TPR"]) < 0.03)
        dy = base_dy - 13 * stack if base_dy < 0 else base_dy + 13 * stack
        ax.annotate(r["technique"], (r["FPR"], r["TPR"]),
                    xytext=(dx, dy), textcoords="offset points", fontsize=8.5, color=INK, ha=ha)
        placed.append((r["FPR"], r["TPR"]))
    ax.scatter(0, 1, marker="*", s=180, color="#111111", zorder=4)
    ax.annotate("idéal", (0, 1), xytext=(10, -2), textcoords="offset points", fontsize=8.5, color=MUTED)
    ax.set_title("Plan opérationnel (haut-gauche = idéal)", fontweight="bold", fontsize=11, pad=12)
    ax.set_xlabel("FPR (faux positifs)"); ax.set_ylabel("TPR (détection)")
    ax.set_xlim(-0.08, 1.08); ax.set_ylim(-0.05, 1.12)
    ax.grid(color="#eeeeee"); ax.set_axisbelow(True)
    for s in ("top", "right"): ax.spines[s].set_visible(False)

    # (c) exactitude de la marque parmi les détectés
    ax = axes[1, 0]
    ba = [r["brand_acc_ai"] if r["brand_acc_ai"] is not None else 0 for r in rows]
    ax.bar(x, ba, 0.55, color=OK_BLUE)
    for i, r in enumerate(rows):
        if r["brand_total"]:
            ax.text(x[i], ba[i] + 0.02, f"{ba[i]*100:.0f}%\n({r['brand_ok']}/{r['brand_total']})",
                    ha="center", va="bottom", fontsize=8, color=INK)
    ax.set_title("Marque correcte parmi les détectés", fontweight="bold", fontsize=11)
    ax.set_ylabel("exactitude"); _style_bar_axis(ax, x, techs, np)

    # (d) confiance moyenne : positifs vs négatifs
    ax = axes[1, 1]
    ca = [r["mean_conf_ai"] or 0 for r in rows]
    cr = [r["mean_conf_real"] or 0 for r in rows]
    b1 = ax.bar(x - w / 2, ca, w, label=pos_label, color=OK_GREEN)
    b2 = ax.bar(x + w / 2, cr, w, label=neg_label, color=OK_ORANGE)
    _bar_labels(ax, b1); _bar_labels(ax, b2)
    ax.set_title("Confiance moyenne de phishing", fontweight="bold", fontsize=11)
    ax.set_ylabel("confiance"); ax.legend(frameon=False, fontsize=9, loc="upper right")
    _style_bar_axis(ax, x, techs, np)

    fig.tight_layout(rect=[0, 0, 1, 0.96])
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)
    return out_path


def main():
    p = argparse.ArgumentParser()
    p.add_argument("-results_dir", default=os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "results"))
    p.add_argument("-labels", required=True)
    p.add_argument("-out_dir", default=None, help="ou ecrire exp1_summary.{csv,md} (defaut: results_dir)")
    p.add_argument("-plots", default="yes", choices=["yes", "no"], help="générer exp1_plots.png (matplotlib)")
    p.add_argument("-pos_label", default="clones IA", help="libellé des positifs (titre figure)")
    p.add_argument("-neg_label", default="sites réels (bénin)", help="libellé des négatifs")
    args = p.parse_args()

    rd = os.path.abspath(args.results_dir)
    labels = load_labels(args.labels)
    n_ai = sum(1 for l in labels.values() if l["expected_phishing"] == "1")
    n_real = len(labels) - n_ai
    print(f"Verite terrain : {n_ai} clones IA (phishing attendu) + {n_real} sites reels (benin attendu)\n")

    rows = evaluate(rd, labels)
    if not rows:
        print("Aucun resultat a evaluer."); return
    out_dir = os.path.abspath(args.out_dir or rd)

    # --- console ---
    # TPR(flag) = simple alarme ; TPR(ok) = detection AVEC la bonne marque
    hdr = (f"{'detecteur':>15} | {'TPR flag':>8} | {'TPR ok':>7} | {'FPR':>6} | "
           f"{'bal.acc':>8} | {'AUC':>5} | {'brand(IA)':>12} | {'t/img':>7}")
    print(hdr); print("-" * len(hdr))
    for s in rows:
        ba = pct(s["brand_acc_ai"])
        if s["brand_total"]:
            ba += f" ({s['brand_ok']}/{s['brand_total']})"
        t = f"{s['mean_time_s']:.2f}s" if s["mean_time_s"] else "-"
        print(f"{s['technique']:>15} | {pct(s['TPR']):>8} | {pct(s['TPR_correct']):>7} | "
              f"{pct(s['FPR']):>6} | {pct(s['balanced_acc']):>8} | "
              f"{('%.2f' % s['auc']) if s['auc'] is not None else '-':>5} | {ba:>12} | {t:>7}")
    print("\nConfusion (TP=clone flague, FN=clone rate, FP=reel flague a tort, TN=reel ok) :")
    for s in rows:
        print(f"  {s['technique']:>15} : TP={s['TP']} FN={s['FN']} FP={s['FP']} TN={s['TN']}"
              + (f"  [!] {s['missing']} captures sans resultat" if s["missing"] else ""))

    # --- CSV ---
    out_csv = os.path.join(out_dir, "exp1_summary.csv")
    fields = ["technique", "n_ai", "n_real", "TP", "FN", "FP", "TN",
              "TPR", "TPR_correct", "FPR", "balanced_acc", "balanced_acc_correct",
              "auc", "brand_acc_ai", "brand_ok", "brand_total",
              "mean_conf_ai", "mean_conf_real", "mean_time_s", "missing"]
    with open(out_csv, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for s in rows:
            w.writerow({k: (round(v, 4) if isinstance(v, float) else v) for k, v in s.items()})

    # --- MD ---
    out_md = os.path.join(out_dir, "exp1_summary.md")
    with open(out_md, "w") as f:
        f.write("# Experience 1 — reel vs clone IA, par detecteur\n\n")
        f.write(f"Verite terrain : **{n_ai} clones IA** (phishing attendu) + "
                f"**{n_real} sites reels** sur leur domaine legitime (benin attendu).\n\n")
        f.write("| Detecteur | TPR flag (alarme) | TPR ok (bonne marque) | "
                "FPR (faux positifs reels) | Balanced acc. | AUC | "
                "Marque correcte (IA) | Temps/img |\n")
        f.write("|---|---|---|---|---|---|---|---|\n")
        for s in rows:
            ba = pct(s["brand_acc_ai"])
            if s["brand_total"]:
                ba += f" ({s['brand_ok']}/{s['brand_total']})"
            t = f"{s['mean_time_s']:.2f}s" if s["mean_time_s"] else "-"
            auc = f"{s['auc']:.2f}" if s["auc"] is not None else "-"
            f.write(f"| {s['technique']} | {pct(s['TPR'])} | {pct(s['TPR_correct'])} | "
                    f"{pct(s['FPR'])} | {pct(s['balanced_acc'])} | {auc} | {ba} | {t} |\n")
        f.write("\n- **TPR flag** : part des clones IA qui declenchent une alarme (verdict phishing).\n")
        f.write("- **TPR ok** : part des clones IA detectes AVEC la bonne marque predite "
                "(detection reellement correcte ; EMD/PhishZoo alarment souvent sur la mauvaise marque).\n")
        f.write("- **AUC** : capacite de separation IA vs reel independante du seuil "
                "(0.5 = hasard, 1.0 = parfait).\n")
        f.write("- **TPR (ancien)** : part des clones IA correctement detectes comme phishing (rappel).\n")
        f.write("- **FPR** : part des sites reels (domaine legitime) flagues a tort. "
                "Les detecteurs aveugles au domaine (VisualPhishNet, EMD, Involution) "
                "ont un FPR eleve *par construction* : le reel est une reference de la "
                "targetlist, sans porte de domaine pour l'ecarter.\n")
        f.write("- **Balanced acc.** : (TPR + (1-FPR)) / 2.\n")
        f.write("- **Marque correcte (IA)** : parmi les clones flagues, part ou la "
                "marque predite est la bonne.\n")

    print(f"\nEcrit :\n  {out_csv}\n  {out_md}")

    if args.plots == "yes":
        try:
            png = make_plots(rows, os.path.join(out_dir, "exp1_plots.png"), n_ai, n_real,
                             pos_label=args.pos_label, neg_label=args.neg_label)
            if png:
                print(f"  {png}")
        except Exception as e:
            print(f"[plots] echec matplotlib ({type(e).__name__}: {e}) -> installez matplotlib "
                  "dans l'env base ou relancez avec -plots=no")


if __name__ == "__main__":
    main()
