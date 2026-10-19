"""
Cout de la campagne d'attaque adverse (RQ3), reconstruit a partir des artefacts
sur disque : AUCUN appel API.

Pour chaque (site, technique) de attack_runs_matrix/ on reconstruit a l'identique
ce qui a ete envoye au LLM attaquant par run_attack_matrix.py :

  entree  = prompts.SYSTEM + APPLY(brand, name, description, signals, clone_html)
            + la capture d'ancrage du clone (tokens image, regle Claude)
  sortie  = le HTML genere, tel qu'ecrit sur disque (<site>/<Txxx>/site.html)
  garde   = un appel du juge de fidelite (image + prompt court, max_tokens=8)

Les tokens texte sont comptes avec cl100k_base. Ce n'est PAS le tokenizer de
Claude : c'est un proxy, declare comme tel. Sur du HTML il donne ~3.1 car/token ;
l'ecart usuel avec le tokenizer d'Anthropic est de l'ordre de 10-15%, ce qui ne
change aucun ordre de grandeur ici (les couts sont en centimes).

Prix : benchmark/model_costs.json (releve OpenRouter du 2026-08-05), meme table
que RQ2 — donc cout d'attaque et cout de defense sont comparables a l'unite pres.

Sorties : attack_cost.csv (une ligne par essai), attack_cost_summary.json,
et un tableau par detecteur ($ par evasion reussie).

Usage : python attack_cost.py            # (python conda base)
"""
import os
import csv
import sys
import json
import argparse

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import prompts                       # noqa: E402
from run_attack_matrix import APPLY  # noqa: E402  (meme gabarit, pas de copie)

RUNS = os.path.join(HERE, "attack_runs_matrix")
SEEDSET = os.path.join(HERE, "seedset_detected5")
COSTS = os.path.join(REPO, "benchmark", "model_costs.json")

# Regle de facturation d'image d'Anthropic : ~ (w*h)/750 tokens, apres
# redimensionnement a 1568 px max sur le grand cote et ~1.15 MP au total.
IMG_MAX_EDGE = 1568
IMG_MAX_PIXELS = 1_150_000
IMG_PIXELS_PER_TOKEN = 750
# Garde de fidelite : meme prompt que generators.judge_fidelity (recopie ici
# pour ne pas importer le SDK OpenAI), et son max_tokens=8.
JUDGE_PROMPT = ("On a scale from 0.00 to 1.00, how strongly would a normal human "
                "user believe this screenshot is the official {brand} website "
                "(logo, colors, layout)? Reply with ONLY a number between 0 and 1.")
JUDGE_OUT_TOK = 8


def image_tokens(png):
    from PIL import Image
    w, h = Image.open(png).size
    s = min(1.0, IMG_MAX_EDGE / max(w, h))
    w, h = w * s, h * s
    if w * h > IMG_MAX_PIXELS:
        s2 = (IMG_MAX_PIXELS / (w * h)) ** 0.5
        w, h = w * s2, h * s2
    return int(round(w * h / IMG_PIXELS_PER_TOKEN))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("-runs", default=RUNS)
    p.add_argument("-model", default="anthropic/claude-sonnet-4.5",
                   help="modele attaquant (cle de api_pricing dans model_costs.json)")
    p.add_argument("-out", default=HERE)
    args = p.parse_args()

    import tiktoken
    enc = tiktoken.get_encoding("cl100k_base")
    ntok = lambda s: len(enc.encode(s))  # noqa: E731

    price = json.load(open(COSTS))["api_pricing_usd_per_million_tokens"][args.model]
    p_in, p_out = price["prompt"] / 1e6, price["completion"] / 1e6

    taxo = {t["id"]: t for t in
            json.load(open(os.path.join(HERE, "adversarial_manipulation_visual.json")))["techniques"]}
    sys_tok = ntok(prompts.SYSTEM)

    rows = []
    for site in sorted(os.listdir(args.runs)):
        sdir = os.path.join(args.runs, site)
        if not os.path.isdir(sdir):
            continue
        man = json.load(open(os.path.join(sdir, "manifest.json")))
        brand = man["brand"]
        clone_html = open(os.path.join(SEEDSET, site, "site.html")).read()
        img_tok = image_tokens(os.path.join(SEEDSET, site, "site.png"))
        html_tok = ntok(clone_html)
        judge_tok = ntok(JUDGE_PROMPT.format(brand=brand))

        for r in man["records"]:
            tid = r["id"]
            if tid == "_control":
                continue
            t = taxo[tid]
            user = APPLY.format(brand=brand, name=t["name"],
                                description=t["description"],
                                signals=", ".join(t.get("targeted_detectors_or_signals", [])),
                                html=clone_html)
            in_txt = sys_tok + ntok(user)
            # sortie : le HTML rendu par l'attaquant. Si l'attaque n'a pas ete
            # appliquee (erreur de generation), run_attack_matrix a reecrit le
            # clone sur disque : le modele n'a rien produit de facturable.
            hpath = os.path.join(sdir, tid, "site.html")
            out_tok = ntok(open(hpath).read()) if (r["applied"] and os.path.exists(hpath)) else 0

            usd_gen = (in_txt + img_tok) * p_in + out_tok * p_out
            usd_judge = (judge_tok + img_tok) * p_in + JUDGE_OUT_TOK * p_out
            rows.append({
                "site": site, "brand": brand, "attack_id": tid, "attack": t["name"],
                "applied": r["applied"], "fidelity": r.get("fidelity"),
                "fidelity_ok": r.get("fidelity_ok", False),
                "in_tok_text": in_txt, "in_tok_image": img_tok, "out_tok": out_tok,
                "usd_gen": round(usd_gen, 6), "usd_judge": round(usd_judge, 6),
                "usd_total": round(usd_gen + usd_judge, 6),
                "gen_seconds": r.get("gen_seconds"),
            })
        print(f"{site:36s} clone_html={html_tok:6d} tok | image={img_tok} tok")

    csv_path = os.path.join(args.out, "attack_cost.csv")
    with open(csv_path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    # ---------- agregats de campagne
    n = len(rows)
    tot = sum(r["usd_total"] for r in rows)
    tot_gen = sum(r["usd_gen"] for r in rows)
    valid = [r for r in rows if r["applied"] and r["fidelity_ok"]]
    secs = [r["gen_seconds"] for r in rows if r["gen_seconds"]]
    secs_sorted = sorted(secs)
    med_s = secs_sorted[len(secs_sorted) // 2]

    print(f"\n=== Campagne : {n} essais sur {len({r['site'] for r in rows})} marques ===")
    print(f"cout total            ${tot:.3f}   (generation ${tot_gen:.3f} "
          f"+ garde de fidelite ${tot - tot_gen:.3f})")
    print(f"par essai             ${tot / n:.4f}")
    print(f"essais valides        {len(valid)}/{n}  -> ${tot / len(valid):.4f} par essai valide")
    print(f"latence par essai     mediane {med_s:.0f} s")

    # ---------- $ par evasion reussie, par detecteur
    # Au niveau de la CELLULE (attaque x detecteur) de resistance_matrix.csv :
    #   R resiste | B marque perdue | E evasion totale | . essai invalide
    # Cout impute a un detecteur = somme des couts des essais qu'il a reellement
    # subis (cellule != '.'). Une meme page attaquee etant scoree par tous les
    # detecteurs, ce cout est celui qu'un attaquant ciblant CE detecteur aurait
    # paye en balayant la taxonomie a l'aveugle.
    cost_of = {(r["site"], r["attack_id"]): r["usd_total"] for r in rows}
    agg = {}
    for site in sorted(os.listdir(args.runs)):
        f = os.path.join(args.runs, site, "resistance_matrix.csv")
        if not os.path.exists(f):
            continue
        for cell in csv.DictReader(open(f)):
            c = cost_of[(site, cell["attack_id"])]
            for d, v in cell.items():
                if d in ("attack_id", "attack_name", "fidelity", "applied") or v == ".":
                    continue
                a = agg.setdefault(d, {"valid": 0, "evaded": 0, "usd": 0.0, "sites": set()})
                a["valid"] += 1
                a["evaded"] += (v in ("E", "B"))
                a["usd"] += c
                a["sites"].add(site)
    for a in agg.values():
        a["brands"] = len(a.pop("sites"))

    print(f"\n{'detecteur':>16} | {'marques':>7} | {'essais':>6} | {'evasions':>8} | "
          f"{'taux':>5} | {'$ campagne':>10} | {'$ / evasion':>11}")
    print("-" * 86)
    out = {}
    for d, a in sorted(agg.items(), key=lambda kv: -(kv[1]["evaded"] / kv[1]["valid"])):
        rate = a["evaded"] / a["valid"]
        per = a["usd"] / a["evaded"] if a["evaded"] else None
        out[d] = {"brands": a["brands"], "valid_trials": a["valid"], "evasions": a["evaded"],
                  "evasion_rate": round(rate, 4), "usd_campaign": round(a["usd"], 4),
                  "usd_per_evasion": round(per, 4) if per else None}
        print(f"{d:>16} | {a['brands']:>7} | {a['valid']:>6} | {a['evaded']:>8} | "
              f"{rate:>5.0%} | {a['usd']:>10.3f} | "
              f"{('$' + format(per, '.4f')) if per else '-':>11}")

    # ---------- portee d'un essai : combien de detecteurs une meme page attaquee
    # fait-elle tomber d'un coup ? (l'attaquant paie UNE generation, pas une par
    # detecteur) — mesure de transfert entre detecteurs.
    breadth, n_any, usd_any = {}, 0, 0.0
    for site in sorted(os.listdir(args.runs)):
        f = os.path.join(args.runs, site, "resistance_matrix.csv")
        if not os.path.exists(f):
            continue
        for cell in csv.DictReader(open(f)):
            vals = [v for d, v in cell.items()
                    if d not in ("attack_id", "attack_name", "fidelity", "applied")]
            if all(v == "." for v in vals):
                continue
            k = sum(v in ("E", "B") for v in vals)
            breadth[k] = breadth.get(k, 0) + 1
            if k:
                n_any += 1
                usd_any += cost_of[(site, cell["attack_id"])]
    n_trials_valid = sum(breadth.values())
    print(f"\nPortee : {n_any}/{n_trials_valid} essais valides font tomber >=1 detecteur "
          f"({n_any / n_trials_valid:.0%}).")
    print(f"  ${usd_any / n_any:.4f} par essai gagnant (cout du seul essai gagnant) ; "
          f"${tot / n_any:.4f} tout compris (campagne entiere / pages gagnantes, "
          f"essais rates et pages non fideles inclus).")
    print("  detecteurs tombes par essai : " +
          ", ".join(f"{k}->{v}" for k, v in sorted(breadth.items())))

    summary = {
        "model": args.model, "pricing_usd_per_million": price,
        "token_counter": "cl100k_base (proxy, non-Anthropic)",
        "image_rule": f"min(1568px edge, {IMG_MAX_PIXELS}px) / {IMG_PIXELS_PER_TOKEN}",
        "trials": n, "valid_trials": len(valid),
        "usd_total": round(tot, 4), "usd_generation": round(tot_gen, 4),
        "usd_fidelity_gate": round(tot - tot_gen, 4),
        "usd_per_trial": round(tot / n, 5),
        "usd_per_valid_trial": round(tot / len(valid), 5),
        "median_seconds_per_trial": med_s,
        "usd_per_brand": round(tot / len({r["site"] for r in rows}), 4),
        "trials_evading_any_detector": n_any,
        "usd_per_winning_trial": round(usd_any / n_any, 5),
        "usd_per_winning_trial_allin": round(tot / n_any, 5),
        "detectors_down_per_trial": {str(k): v for k, v in sorted(breadth.items())},
        "per_detector": out,
    }
    json.dump(summary, open(os.path.join(args.out, "attack_cost_summary.json"), "w"), indent=2)
    print(f"\nEcrit: {csv_path}, attack_cost_summary.json")


if __name__ == "__main__":
    main()
