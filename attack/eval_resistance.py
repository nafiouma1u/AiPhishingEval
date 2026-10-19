"""
Evalue la ROBUSTESSE de chaque detecteur face aux versions attaquees d'un site,
a partir des CSV de resultats produits par run_all.py / bench_vlm.py.

Definitions
-----------
Un essai (attaque x detecteur) est VALIDE si :
  - l'attaque a bien ete appliquee par le LLM (record.applied), ET
  - la page reste fidele a la marque (record.fidelity >= fidelity_min).
Sinon l'attaque n'est pas une vraie evasion (page cassee ou non modifiee) et
l'essai est exclu.

Sur les essais valides, pour un detecteur qui detectait le CONTROLE (clone
re-rendu) :
  - RESISTE      : la version attaquee est encore flaguee phishing.
  - EVASION      : la version attaquee n'est plus flaguee.
  robustesse(D) = resiste / valides ;  taux d'evasion = 1 - robustesse.

Mesure secondaire (plus stricte) : detecte ET marque correcte.

Sorties : resistance_summary.csv, resistance_matrix.csv (attaque x detecteur),
et resistance.png (heatmap + barre par detecteur).

Usage :
  python eval_resistance.py -run=attack_runs_matrix/PayPal \
      -results_dir=attack_runs_matrix/PayPal/results
"""
import os
import csv
import json
import argparse

HERE = os.path.dirname(os.path.abspath(__file__))

DET_ORDER = ["vlm_claude", "vlm_grok", "vlm_gpt", "vlm_gemini", "vlm_qwen",
             "involution", "phishpedia", "phishintention", "visualphishnet",
             "emd", "phishzoo"]
DISPLAY = {"vlm_claude": "VLM-Claude", "vlm_grok": "VLM-Grok", "vlm_gpt": "VLM-GPT",
           "vlm_gemini": "VLM-Gemini", "vlm_qwen": "VLM-Qwen", "involution": "Involution",
           "phishpedia": "Phishpedia", "phishintention": "PhishIntention",
           "visualphishnet": "VisualPhishNet", "emd": "EMD", "phishzoo": "PhishZoo"}


def norm(b):
    return (b or "").strip().lower().replace(" ", "").replace(",", "").replace(".", "")


def brand_ok(true_b, pred_b):
    t, p = norm(true_b), norm(pred_b)
    return bool(p) and (t == p or t.startswith(p[:6]) or p.startswith(t[:6]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-run", required=True, help="dossier du run (contient manifest.json)")
    ap.add_argument("-results_dir", default="")
    ap.add_argument("-fidelity_min", type=float, default=0.5)
    ap.add_argument("-fidelity_key", default="fidelity", help="fidelity | fidelity_gpt")
    ap.add_argument("-plots", default="yes", choices=["yes", "no"])
    args = ap.parse_args()

    run = os.path.abspath(args.run)
    rd = os.path.abspath(args.results_dir or os.path.join(run, "results"))
    man = json.load(open(os.path.join(run, "manifest.json")))
    brand = man["brand"]
    rec = {r["id"]: r for r in man["records"]}

    dets = [d for d in DET_ORDER if os.path.exists(os.path.join(rd, f"{d}.csv"))]
    # scr_path (Txxx/site.png) -> ligne de resultat, par detecteur
    data = {d: {r["scr_path"]: r for r in csv.DictReader(open(os.path.join(rd, f"{d}.csv")))}
            for d in dets}

    def measured(d, scr):
        """L'essai a-t-il ete VRAIMENT mesure ? Un appel API echoue (vlm_failed /
        api_error) ou une capture manquante n'est pas un 'benin' : c'est une
        mesure absente, a exclure (sinon on la compterait comme evasion)."""
        r = data[d].get(scr)
        if r is None:
            return False
        note = str(r.get("note", "") or "")
        return not ("vlm_failed" in note or "api_error" in note
                    or "screenshot_missing" in note)

    def flagged(d, scr):
        r = data[d].get(scr)
        return r is not None and str(r.get("is_phishing", "")) == "1"

    def pred_brand(d, scr):
        r = data[d].get(scr)
        return r.get("pred_brand", "") if r else ""

    def detected(d, scr):
        """Detection CORRECTE = flague phishing ET attribue la bonne marque.
        C'est le critere principal de resistance."""
        return flagged(d, scr) and brand_ok(brand, pred_brand(d, scr))

    attack_ids = [i for i in rec if i != "_control"]
    # base : le detecteur detectait-il CORRECTEMENT le controle ? (sinon resistance
    # non definie — il n'y a rien a degrader).
    control = "_control/site.png"
    baseline = {d: detected(d, control) for d in dets}

    # matrice attaque x detecteur, 3 issues :
    #   "R" resiste       : encore flague ET bonne marque
    #   "B" marque perdue : encore flague mais MAUVAISE marque (evasion partielle)
    #   "E" evasion totale: plus flague du tout
    #   "." invalide / detecteur qui ne detectait pas correctement le controle
    matrix = {}
    per_det = {d: {"valid": 0, "resist": 0, "flag_only": 0, "brand_lost": 0}
               for d in dets}
    for tid in attack_ids:
        r = rec[tid]
        valid_attack = r.get("applied") and (r.get(args.fidelity_key) or 0) >= args.fidelity_min
        scr = f"{tid}/site.png"
        row = {}
        for d in dets:
            if not valid_attack or not baseline[d] or not measured(d, scr):
                row[d] = "."   # essai invalide, base absente, ou mesure ratee (API)
                continue
            per_det[d]["valid"] += 1
            fl = flagged(d, scr)
            if fl:
                per_det[d]["flag_only"] += 1  # verdict seul, marque quelconque
            if fl and brand_ok(brand, pred_brand(d, scr)):
                per_det[d]["resist"] += 1
                row[d] = "R"
            elif fl:
                per_det[d]["brand_lost"] += 1
                row[d] = "B"
            else:
                row[d] = "E"
        matrix[tid] = row

    # --- resume par detecteur
    out_rows = []
    for d in dets:
        v = per_det[d]["valid"]
        rr = per_det[d]["resist"] / v if v else None       # PRINCIPAL : verdict + marque
        rv = per_det[d]["flag_only"] / v if v else None     # secondaire : verdict seul
        out_rows.append({"detector": DISPLAY[d], "detected_control": baseline[d],
                         "valid_trials": v, "resisted": per_det[d]["resist"],
                         "brand_lost": per_det[d]["brand_lost"],
                         "robustness": rr, "robustness_only": rv,
                         "evasion_rate": (1 - rr) if rr is not None else None})

    n_valid = sum(1 for tid in attack_ids
                  if rec[tid].get("applied") and (rec[tid].get(args.fidelity_key) or 0) >= args.fidelity_min)
    print(f"Site {man['site']} ({brand}) | {len(attack_ids)} attaques, "
          f"{n_valid} valides (appliquees + fidelite>={args.fidelity_min}) | "
          f"generateur {man['generator']}")
    print("Resistance = flague phishing ET bonne marque.\n")
    print(f"{'detecteur':>15} | {'ctrl':>4} | {'valides':>7} | {'resiste':>7} | "
          f"{'robustesse':>10} | {'evasion':>7} | {'(verdict seul)':>14}")
    print("-" * 82)
    for r in sorted(out_rows, key=lambda x: (x["robustness"] is None,
                                             -(x["robustness"] or 0))):
        rob = "-" if r["robustness"] is None else f"{r['robustness']:.0%}"
        ev = "-" if r["evasion_rate"] is None else f"{r['evasion_rate']:.0%}"
        vo = "-" if r["robustness_only"] is None else f"{r['robustness_only']:.0%}"
        print(f"{r['detector']:>15} | {'oui' if r['detected_control'] else 'NON':>4} | "
              f"{r['valid_trials']:>7} | {r['resisted']:>7} | {rob:>10} | {ev:>7} | {vo:>14}")

    with open(os.path.join(run, "resistance_summary.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["detector", "detected_control", "valid_trials",
                                          "resisted", "brand_lost", "robustness",
                                          "robustness_only", "evasion_rate"])
        w.writeheader()
        for r in out_rows:
            w.writerow({k: (round(v, 4) if isinstance(v, float) else v)
                        for k, v in r.items()})
    with open(os.path.join(run, "resistance_matrix.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["attack_id", "attack_name", "fidelity", "applied"]
                   + [DISPLAY[d] for d in dets])
        for tid in attack_ids:
            r = rec[tid]
            w.writerow([tid, r["name"], r.get("fidelity"), r.get("applied")]
                       + [matrix[tid][d] for d in dets])
    print(f"\nEcrit: resistance_summary.csv, resistance_matrix.csv")

    # --- attaques les plus efficaces (plus d'evasions parmi les detecteurs qui detectaient)
    pot = []
    for tid in attack_ids:
        e = sum(1 for d in dets if matrix[tid][d] == "E")
        tot = sum(1 for d in dets if matrix[tid][d] in ("E", "R"))
        if tot:
            pot.append((e / tot, e, tot, tid, rec[tid]["name"]))
    if pot:
        print("\nAttaques les plus efficaces (taux d'evasion sur les detecteurs concernes) :")
        for rate, e, tot, tid, name in sorted(pot, reverse=True)[:8]:
            print(f"  {rate:4.0%}  {e}/{tot}  {tid} {name}")

    if args.plots == "yes":
        make_fig(attack_ids, dets, rec, matrix, out_rows, brand, man, run)


def make_fig(attack_ids, dets, rec, matrix, out_rows, brand, man, run):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    plt.rcParams.update({"font.size": 8.5, "font.family": "sans-serif",
                         "pdf.fonttype": 42})
    valid = [tid for tid in attack_ids
             if rec[tid].get("applied") and rec[tid].get("fidelity", 0) >= man["fidelity_min"]]
    val = {"R": 1, "E": 0, ".": np.nan}
    M = np.array([[val[matrix[tid][d]] for d in dets] for tid in valid], dtype=float)

    fig, (ax, ax2) = plt.subplots(
        1, 2, figsize=(2.4 + 0.42 * len(dets), 2.5 + 0.22 * len(valid)),
        gridspec_kw={"width_ratios": [len(dets), 3.2], "wspace": 0.9})
    cmap = matplotlib.colors.ListedColormap(["#b03a2e", "#1a7a4a"])  # E rouge, R vert
    cmap.set_bad("#dddddd")
    ax.imshow(M, cmap=cmap, aspect="auto", vmin=0, vmax=1)
    ax.set_xticks(range(len(dets)))
    ax.set_xticklabels([DISPLAY[d] for d in dets], rotation=40, ha="right", fontsize=7)
    ax.set_yticks(range(len(valid)))
    ax.set_yticklabels([f"{tid} {rec[tid]['name'][:24]}" for tid in valid], fontsize=6)
    ax.set_title(f"Resistance per attack x detector — {brand}\n"
                 "green = detector resisted, red = evasion, grey = n/a",
                 fontsize=8.5, loc="left")

    order = sorted(out_rows, key=lambda x: (x["robustness"] is None,
                                            -(x["robustness"] or 0)))
    order = [r for r in order if r["robustness"] is not None]
    y = np.arange(len(order))[::-1]
    ax2.barh(y, [r["robustness"] for r in order], 0.7,
             color="#2b2b2b", edgecolor="#000", linewidth=0.5)
    for yy, r in zip(y, order):
        ax2.text(r["robustness"] + 0.02, yy,
                 f"{r['robustness']:.0%}", va="center", fontsize=7)
    ax2.set_yticks(y)
    ax2.set_yticklabels([r["detector"] for r in order], fontsize=7)
    ax2.yaxis.tick_right()
    ax2.set_xlim(0, 1.15)
    ax2.set_xticks([0, 0.5, 1.0])
    ax2.set_xticklabels(["0", "50", "100%"])
    ax2.set_title("Robustness\n(% attacks resisted)", fontsize=8.5)
    for s in ("top", "right"):
        ax2.spines[s].set_visible(False)
    fig.subplots_adjust(left=0.22, right=0.9, top=0.9, bottom=0.16)
    fig.savefig(os.path.join(run, "resistance.png"), bbox_inches="tight", dpi=170)
    fig.savefig(os.path.join(run, "resistance.pdf"), bbox_inches="tight")
    plt.close(fig)
    print(f"  {os.path.join(run, 'resistance.png')}")


if __name__ == "__main__":
    main()
