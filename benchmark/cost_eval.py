"""
Evaluation du COUT de traitement de chaque detecteur sur data/bench_full.

Croise trois sources :
  - les temps par site mesures dans les CSV de resultats (colonne time_seconds) ;
  - les faits modeles mesures dans model_costs.json (parametres, MACs, poids) ;
  - le prix API releve pour les VLM, et un tarif CPU parametrable pour le reste.

Colonnes produites
------------------
  s/site (med, p95)   latence par capture
  sites/h             debit
  params (M)          parametres appris, tous composants confondus
  GMACs/site          cout arithmetique compose (voir model_costs.json)
  poids (Mo)          taille des modeles sur disque
  cache TL (Mo)       encodage de la targetlist a stocker (amorti)
  $/1000 sites        cout direct
  $/detection         cout rapporte aux vrais positifs (efficacite reelle)

Definition du cout — modele SYMETRIQUE
--------------------------------------
Toute technique paie DEUX postes ; les locaux ont simplement un poste a zero.

  calcul  (toutes) : temps mur TOTAL mesure sur le corpus x tarif horaire CPU.
          On n'utilise PAS la mediane x n : les distributions sont asymetriques
          (PhishZoo mediane 5.2 s / moyenne 10.9 s -> facteur 2 sur la facture).
  tokens  (VLM)    : tokens d'ENTREE x prix prompt + tokens de SORTIE x prix
          completion. Les deux postes comptent : c'est ce qui separe Gemini
          (432 tokens de sortie/site, raisonnement) de GPT-4o (31). Tokens
          mesures par bench_vlm.py, reessais d'API inclus car ils sont factures.

  $/detection = (calcul + tokens) sur tout le corpus / vrais positifs trouves.

NUANCE sur le poste calcul des VLM : leur latence est surtout de l'attente
reseau, machine locale au repos. La facturer au plein tarif CPU est donc
GENEREUX — en pratique on lance des dizaines de requetes en parallele sur une
seule machine et ce poste s'effondre. Il reste marginal (3 a 9% du total VLM),
donc l'inclure ne change pas les conclusions, mais il ne faut pas le lire comme
un cout incompressible.

Pourquoi les detecteurs locaux ne sont pas a 0 : le decaissement sur une machine
deja possedee est nul, mais le temps CPU a un cout d'opportunite (il occupe une
machine, et dimensionne la flotte a l'echelle). Le facturer a un tarif d'instance
est la seule facon de le comparer a un appel API. Pour l'autre cadrage :
-cpu_usd_hour=0 met tous les locaux a zero.

Le tarif CPU est une HYPOTHESE de modelisation, pas une mesure : -cpu_usd_hour.
La valeur par defaut correspond a une petite instance cloud CPU a la demande.
Les detecteurs locaux ont tourne CPU uniquement, sans GPU.

Usage :
  python cost_eval.py
  python cost_eval.py -cpu_usd_hour=0.34 -out_dir=../data/bench_full
"""
import os
import csv
import json
import argparse
import statistics as st

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)

DISPLAY = {"phishpedia": "Phishpedia", "phishintention": "PhishIntention",
           "visualphishnet": "VisualPhishNet", "emd": "EMD", "phishzoo": "PhishZoo",
           "involution": "Involution", "vlm_claude": "VLM-Claude", "vlm_gpt": "VLM-GPT",
           "vlm_gemini": "VLM-Gemini", "vlm_grok": "VLM-Grok",
           "vlm_qwen": "VLM-Qwen-7B (local)"}
ORDER = ["phishpedia", "phishintention", "involution", "visualphishnet", "emd",
         "phishzoo", "vlm_claude", "vlm_gpt", "vlm_gemini", "vlm_grok", "vlm_qwen"]


def compose(spec):
    """(params totaux, GMACs par site) d'un detecteur local, depuis ses composants."""
    if spec.get("api"):
        return None, None
    comps = spec.get("components", {})
    if not comps:
        return 0, spec.get("approx_gmacs_per_site")
    mult = spec.get("multiplicity", {})
    per_img = mult.get("rcnn_per_site", mult.get("forward_per_site", 1.0))
    per_crop = mult.get("crops_per_site", 0.0)
    params = sum(c.get("params", 0) or 0 for c in comps.values())
    g, measured = 0.0, False
    for name, c in comps.items():
        if c.get("gmacs_per_image") is not None:
            k = mult.get("crp_per_site", 1.0) if "crp" in name else per_img
            g += c["gmacs_per_image"] * k
            measured = True
        elif c.get("gmacs_per_crop") is not None:
            g += c["gmacs_per_crop"] * per_crop
            measured = True
    # aucun composant mesure -> None, surtout pas 0.0 (qui se lirait "gratuit")
    return params, (g if measured else None)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("-labels", default=os.path.join(REPO, "data/bench_full/labels.csv"))
    p.add_argument("-results_dir", default=os.path.join(REPO, "data/bench_full/results"))
    p.add_argument("-costs", default=os.path.join(HERE, "model_costs.json"))
    p.add_argument("-out_dir", default=os.path.join(REPO, "data/bench_full"))
    p.add_argument("-cpu_usd_hour", type=float, default=0.0,
                   help="0 = les detecteurs locaux ne coutent rien (defaut). "
                        ">0 ajoute un cout d'opportunite du temps CPU.")
    p.add_argument("-plots", default="yes", choices=["yes", "no"])
    args = p.parse_args()

    MC = json.load(open(args.costs))
    specs = MC["detectors"]
    pricing = MC["api_pricing_usd_per_million_tokens"]
    labels = {r["scr_path"]: r for r in csv.DictReader(open(args.labels))}
    rd = os.path.abspath(args.results_dir)

    rows = []
    for det in ORDER:
        path = os.path.join(rd, f"{det}.csv")
        if not os.path.exists(path):
            continue
        recs = list(csv.DictReader(open(path)))
        times = [float(r["time_seconds"]) for r in recs
                 if r.get("time_seconds") not in ("", "None", None)]
        tp = sum(1 for r in recs if r["is_phishing"] == "1"
                 and labels[r["scr_path"]]["expected_phishing"] == "1")
        spec = specs.get(det, {})
        params, gmacs = compose(spec)

        med = st.median(times) if times else None
        ts = sorted(times)
        p95 = ts[int(0.95 * (len(ts) - 1))] if ts else None
        total_h = sum(times) / 3600 if times else 0.0

        # Cout monetaire : les detecteurs locaux ne sont factures par personne
        # -> 0 par definition. Les VLM sont factures a l'appel, sur leurs tokens
        # d'ENTREE et de SORTIE. -cpu_usd_hour > 0 ajoute en option un cout
        # d'opportunite du temps CPU (0 par defaut).
        usd_compute = (total_h / len(recs) * args.cpu_usd_hour) if recs else 0.0
        tok_in = spec.get("prompt_tokens_per_site")
        tok_out = spec.get("completion_tokens_per_site")
        if spec.get("api"):
            pr = pricing[spec["model"]]
            usd_tokens = (tok_in * pr["prompt"] + tok_out * pr["completion"]) / 1e6
            kind = "VLM (API)"
        else:
            # un VLM local consomme des tokens mais ne les facture pas
            usd_tokens = 0.0
            kind = "VLM (local)" if spec.get("local_vlm") else "local"
        usd_site = usd_compute + usd_tokens

        rows.append({
            "det": det, "name": DISPLAY[det], "kind": kind,
            "med": med, "p95": p95, "sites_h": 3600 / med if med else None,
            "params_m": params / 1e6 if params is not None else None,
            "gmacs": gmacs,
            "weights_mb": spec.get("weights_mb"),
            "cache_mb": spec.get("targetlist_cache_mb"),
            "usd_1k": usd_site * 1000, "usd_1k_compute": usd_compute * 1000,
            "usd_1k_tokens": usd_tokens * 1000,
            "tok_in": tok_in, "tok_out": tok_out,
            "gflops": (gmacs * 2) if gmacs is not None else None,
            "usd_per_tp": usd_site * len(recs) / tp if tp else None,
            "tp": tp, "n": len(recs), "total_h": total_h,
        })

    # cout croissant, puis latence : les locaux (tous a $0) restent ordonnes
    rows.sort(key=lambda r: (r["usd_1k"], r["med"] if r["med"] else 0))

    def f(v, spec="{:.2f}"):
        return "—" if v is None else spec.format(v)

    print(f"Processing cost on bench_full ({rows[0]['n']} screenshots, CPU-only)\n")
    hdr = (f"{'detector':>15} {'type':>10} {'time/site':>10} {'p95 s':>7} "
           f"{'sites/h':>8} {'params M':>9} {'GFLOPs':>8} {'tok in':>7} "
           f"{'tok out':>8} {'$/1k sites':>11} {'$/detection':>12}")
    print(hdr)
    print("-" * len(hdr))
    for r in rows:
        print(f"{r['name']:>15} {r['kind']:>10} {f(r['med'], '{:.2f}'):>10} "
              f"{f(r['p95']):>7} {f(r['sites_h'], '{:.0f}'):>8} "
              f"{f(r['params_m'], '{:.1f}'):>9} {f(r['gflops'], '{:.1f}'):>8} "
              f"{f(r['tok_in'], '{:.0f}'):>7} {f(r['tok_out'], '{:.0f}'):>8} "
              f"{f(r['usd_1k'], '{:.3f}'):>11} {f(r['usd_per_tp'], '{:.5f}'):>12}")

    out = os.path.abspath(args.out_dir)
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "cost_summary.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["detector", "type", "inference_sec_per_site_median",
                    "inference_sec_per_site_p95", "sites_per_hour",
                    "params_millions", "gflops_per_site", "gmacs_per_site",
                    "input_tokens_per_site", "output_tokens_per_site",
                    "weights_mb", "targetlist_cache_mb",
                    "usd_per_1000_sites", "usd_per_true_positive",
                    "true_positives", "n_sites", "total_wall_hours"])
        for r in rows:
            def n(v, d=3):
                return "" if v is None else round(v, d)
            w.writerow([r["name"], r["kind"], n(r["med"]), n(r["p95"]),
                        n(r["sites_h"], 1), n(r["params_m"], 2), n(r["gflops"], 2),
                        n(r["gmacs"], 2), n(r["tok_in"], 1), n(r["tok_out"], 1),
                        r["weights_mb"], r["cache_mb"], n(r["usd_1k"], 4),
                        n(r["usd_per_tp"], 6), r["tp"], r["n"], n(r["total_h"], 3)])
    print(f"\nWritten: {os.path.join(out, 'cost_summary.csv')}")
    if args.plots == "yes":
        make_fig(rows, out, args.cpu_usd_hour)


def make_fig(rows, out, rate):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    plt.rcParams.update({"font.size": 10, "font.family": "sans-serif",
                         "axes.edgecolor": "#444444", "axes.linewidth": 0.8,
                         "pdf.fonttype": 42, "ps.fonttype": 42})
    DARK, LIGHT, MUTED, GRID = "#2b2b2b", "#d5d5d5", "#5a5a5a", "#e6e6e6"

    rs = sorted(rows, key=lambda r: (r["med"] is None, r["med"]))
    n = len(rs)
    y = np.arange(n)[::-1]

    def adapt(v):
        if v >= 100:
            return f"{v:.0f}"
        if v >= 10:
            return f"{v:.1f}"
        if v >= 1:
            return f"{v:.2f}"
        return f"{v:.3f}"

    panels = [
        ("Inference time (s / site)", [r["med"] for r in rs], DARK, None, True,
         "not measured"),
        ("Model size (M parameters)", [r["params_m"] for r in rs], LIGHT, "////", False,
         None),
        ("Compute (GFLOPs / site)", [r["gflops"] for r in rs], LIGHT, "////", True,
         None),
        ("Cost (USD / 1000 sites)", [r["usd_1k"] for r in rs], DARK, None, False,
         "free (local)"),
    ]
    fig, axes = plt.subplots(1, 4, figsize=(16.5, 0.52 * n + 2.3),
                             gridspec_kw={"wspace": 0.07})
    for ax, (title, vals, col, hatch, logx, na_txt) in zip(axes, panels):
        plotted = [0 if (v is None or v == 0) else v for v in vals]
        ax.barh(y, plotted, 0.6, color=col, edgecolor="#000",
                linewidth=0.6, hatch=hatch)
        if logx:
            ax.set_xscale("log")
        finite = [v for v in vals if v]
        top = max(finite) if finite else 1.0
        ax.set_xlim(right=top * (6 if logx else 1.45))
        lo = ax.get_xlim()[0]
        for yy, v, r in zip(y, vals, rs):
            if v is None:
                # le motif d'absence differe : un VLM ne publie pas ses chiffres,
                # un detecteur local non-neuronal n'a simplement pas de reseau
                txt = na_txt or ("API \u2014 undisclosed" if r["kind"].startswith("VLM")
                                 else "non-neural")
                ax.text(lo, yy, "  " + txt, va="center", ha="left",
                        fontsize=7.0, color=MUTED, style="italic")
            elif v == 0:
                ax.text(lo, yy, "  0", va="center", ha="left",
                        fontsize=7.4, color=MUTED)
            else:
                ax.text(v * 1.15 if logx else v + top * 0.02, yy, adapt(v),
                        va="center", ha="left", fontsize=7.4, color=MUTED)
        ax.set_title(title, fontsize=9.5, pad=8)
        ax.set_yticks(y)
        ax.set_ylim(-0.7, n - 0.3)
        ax.grid(axis="x", color=GRID, linewidth=0.7)
        ax.set_axisbelow(True)
        for sp in ("top", "right", "left"):
            ax.spines[sp].set_visible(False)
        ax.tick_params(axis="y", length=0)
    axes[0].set_yticklabels([r["name"] for r in rs], fontsize=9.5)
    for ax in axes[1:]:
        ax.set_yticklabels([])

    fig.suptitle("Processing cost per detector (bench_full, 696 screenshots, CPU-only)",
                 fontsize=11.5, fontweight="bold", y=0.985)
    fig.text(0.006, 0.012,
             "Inference time measured per screenshot. GFLOPs = 2 x measured MACs "
             "(fvcore / paddle.flops / TF profiler); PhishZoo is non-neural. "
             "Local detectors incur no billing, hence $0; VLM cost = measured input + "
             "output tokens x OpenRouter list price.",
             fontsize=7.2, color=MUTED, ha="left")
    fig.subplots_adjust(left=0.093, right=0.995, top=0.875, bottom=0.10)
    fig.savefig(os.path.join(out, "fig_cost.pdf"), bbox_inches="tight")
    fig.savefig(os.path.join(out, "fig_cost.png"), bbox_inches="tight", dpi=200)
    plt.close(fig)
    print(f"  {os.path.join(out, 'fig_cost.pdf')}")


if __name__ == "__main__":
    main()
