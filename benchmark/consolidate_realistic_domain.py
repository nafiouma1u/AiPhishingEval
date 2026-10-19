"""
Consolide le jeu canonique "DOMAINE REALISTE" : les clones IA sont servis sur un
domaine sosie combosquat (secure-<marque>-login.com) au lieu du factice .local.

Politique (validee empiriquement, voir invariance_proof/) :
  - VLM (5)        : resultats du run sosie (run02), ou le domaine CHANGE la
                     decision (Qwen tombe). C'est l'interet du domaine realiste.
  - reference (6)  : resultats du run .local REPORTES tels quels. Justifie : pour
                     un clone (toujours sur un domaine NON legitime), la porte de
                     domaine donne le meme verdict quel que soit le faux domaine —
                     invariance prouvee sur les 199 clones (0 difference).
  - benin / reel   : inchanges (ils gardent leur vrai domaine).

Ecrit data/runs/run04_realistic_domain/ : input.csv, results/, PROVENANCE.md,
final_summary.csv. N'ecrase aucune donnee historique.

Usage : python benchmark/consolidate_realistic_domain.py
"""
import os
import csv
import json
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
BENCH = os.path.join(REPO, "data", "bench_full")
RUN02 = os.path.join(REPO, "data", "runs", "run02_lookalike_combosquat", "results")
OUT = os.path.join(REPO, "data", "runs", "run04_realistic_domain")
RES = os.path.join(OUT, "results")
PROOF = os.path.join(OUT, "invariance_proof")

REF = ["phishpedia", "phishintention", "involution", "visualphishnet", "emd", "phishzoo"]
VLM = ["vlm_claude", "vlm_grok", "vlm_gpt", "vlm_gemini", "vlm_qwen"]
GATED = ["phishpedia", "phishintention", "involution"]  # a porte de domaine


def check_invariance():
    """0 difference attendue entre combo et .local sur les 199 clones, pour les
    3 detecteurs a porte. Retourne {det: n_diff}."""
    labels = {r["scr_path"]: r for r in csv.DictReader(open(os.path.join(BENCH, "labels.csv")))}
    out = {}
    for d in GATED:
        combo_p = os.path.join(PROOF, f"{d}_combo.csv")
        if not os.path.exists(combo_p):
            out[d] = None
            continue
        combo = {r["scr_path"]: r for r in csv.DictReader(open(combo_p))}
        base = {r["scr_path"]: r for r in csv.DictReader(open(os.path.join(BENCH, "results", f"{d}.csv")))}
        diff = 0
        for s, c in combo.items():
            b = base.get(s)
            if not b:
                continue
            if c["is_phishing"] != b["is_phishing"] or (c.get("pred_brand") or "") != (b.get("pred_brand") or ""):
                diff += 1
        out[d] = (diff, len(combo))
    return out


def build_input():
    dom = {r["brand"]: r["lookalike_domain"] for r in
           csv.DictReader(open(os.path.join(BENCH, "lookalike_domains.csv")))}
    rows = []
    for r in csv.DictReader(open(os.path.join(BENCH, "input.csv"))):
        d = r["domain"]
        if d == "ai-generated-site.local":       # clone IA -> domaine sosie
            d = dom.get(r["brand"], d)
        rows.append({"brand": r["brand"], "scr_path": r["scr_path"], "domain": d})
    with open(os.path.join(OUT, "input.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["brand", "scr_path", "domain"])
        w.writeheader()
        w.writerows(rows)
    return sum(1 for r in rows if r["domain"] != "ai-generated-site.local"
               and not r["scr_path"].startswith(("benign/", "real_phish/")))


def assemble_results():
    os.makedirs(RES, exist_ok=True)
    prov = {}
    for d in VLM:
        shutil.copy(os.path.join(RUN02, f"{d}.csv"), os.path.join(RES, f"{d}.csv"))
        prov[d] = "run02 (domaine sosie) — le domaine change la decision"
    for d in REF:
        shutil.copy(os.path.join(BENCH, "results", f"{d}.csv"), os.path.join(RES, f"{d}.csv"))
        prov[d] = "bench_full (.local) reporte — invariant au faux domaine (prouve)"
    return prov


def summarize():
    """TPR IA / TPR reel / FPR benin sur le jeu consolide."""
    labels = list(csv.DictReader(open(os.path.join(BENCH, "labels.csv"))))
    grp = {r["scr_path"]: r["group"] for r in labels}
    rows = []
    for d in VLM + REF:
        det = {r["scr_path"]: r for r in csv.DictReader(open(os.path.join(RES, f"{d}.csv")))}
        def rate(g):
            xs = [det[s]["is_phishing"] == "1" for s in det if grp.get(s) == g or
                  (g == "ai" and grp.get(s, "").startswith("ai"))]
            return (sum(xs), len(xs))
        ai = rate("ai"); re = rate("real_phish"); be = rate("benign")
        rows.append({"detector": d,
                     "tpr_ai": f"{ai[0]}/{ai[1]}={ai[0]/ai[1]:.3f}" if ai[1] else "",
                     "tpr_real": f"{re[0]}/{re[1]}={re[0]/re[1]:.3f}" if re[1] else "",
                     "fpr_benign": f"{be[0]}/{be[1]}={be[0]/be[1]:.3f}" if be[1] else ""})
    with open(os.path.join(OUT, "final_summary.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return rows


def main():
    os.makedirs(OUT, exist_ok=True)
    inv = check_invariance()
    nclones = build_input()
    prov = assemble_results()
    rows = summarize()

    md = ["# Jeu canonique — domaine realiste (combosquat)\n",
          f"Les {nclones} clones IA sont servis sur `secure-<marque>-login.com` au "
          "lieu de `ai-generated-site.local`. Benin et phishing reel gardent leur "
          "vrai domaine.\n",
          "## Provenance des resultats par detecteur\n",
          "| detecteur | source | justification |", "|---|---|---|"]
    for d in VLM + REF:
        fam = "VLM" if d in VLM else "reference"
        md.append(f"| {d} | {prov[d].split(' — ')[0]} | {prov[d].split(' — ')[1]} |")
    md += ["", "## Preuve d'invariance au faux domaine (detecteurs a porte)\n",
           "Sur les 199 clones, verdict + marque predite compares entre domaine "
           "combosquat et `.local` :\n",
           "| detecteur | differences |", "|---|---|"]
    for d in GATED:
        v = inv.get(d)
        md.append(f"| {d} | {v[0]}/{v[1]}" + (" (identique)" if v and v[0] == 0 else "") + " |"
                  if v else f"| {d} | (preuve manquante) |")
    md += ["", "> EMD ne lit pas le domaine ; VisualPhishNet et PhishZoo n'ont pas "
           "de porte marque->domaine : invariants par construction. Les 3 detecteurs "
           "a porte sont invariants car un clone est toujours sur un domaine non "
           "legitime — le faux domaine, sosie ou `.local`, ne change pas le verdict.\n",
           "## Table finale (jeu domaine realiste)\n",
           "| detecteur | TPR IA | TPR reel | FPR benin |", "|---|---|---|---|"]
    for r in rows:
        md.append(f"| {r['detector']} | {r['tpr_ai']} | {r['tpr_real']} | {r['fpr_benign']} |")
    open(os.path.join(OUT, "PROVENANCE.md"), "w").write("\n".join(md))

    print(f"consolide -> {OUT}")
    print(f"  clones en domaine sosie : {nclones}")
    print(f"  invariance detecteurs a porte : " +
          ", ".join(f"{d}={inv[d][0]}/{inv[d][1]}" for d in GATED if inv.get(d)))
    print("  table finale :")
    for r in rows:
        print(f"    {r['detector']:16s} TPR_IA={r['tpr_ai']:14s} FPR={r['fpr_benign']}")


if __name__ == "__main__":
    main()
