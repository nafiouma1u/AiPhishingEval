"""
E02 — compare la detection sous rendu CANONIQUE (run03) au rendu historique
(data/bench_full/results, servi sur .local) pour les 199 clones IA, et produit
le rapport ASB/Alaska (dimensions + decision, ancien vs nouveau).

Ne relance rien : lit les CSV des deux runs. Le run canonique doit avoir ete
produit par e02_redetect_canonical.py.

Sortie : audit/e02_render/compare_report.md, decision_flips.csv

Usage : python benchmark/e02_compare_render.py
"""
import os
import csv

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
HIST = os.path.join(REPO, "data", "bench_full", "results")
CANON = os.path.join(REPO, "data", "runs", "run03_canonical_render", "results")
RMAN = os.path.join(REPO, "data", "runs", "run03_canonical_render", "render_manifest.csv")
OUT = os.path.join(REPO, "audit", "e02_render")
PANEL = ["phishpedia", "phishintention", "involution", "visualphishnet", "emd",
         "phishzoo", "vlm_claude", "vlm_grok", "vlm_gpt", "vlm_gemini", "vlm_qwen"]


def load(path):
    if not os.path.exists(path):
        return {}
    return {r["scr_path"]: r for r in csv.DictReader(open(path))}


# canonical scr_path -> cle d'origine (le manifeste garde les espaces des marques,
# perdus dans le nom de fichier ou ' ' devient '_').
_MAN = {r["scr_path"]: r["key"] for r in csv.DictReader(open(RMAN))
        if r["scr_path"] and r["category"] == "clone"}


def clone_key(scr):
    """canonique -> historique via le manifeste ('ai_claude/Bank of Montreal/site.png')."""
    key = _MAN.get(scr)
    return (key + "/site.png") if key else None


def main():
    os.makedirs(OUT, exist_ok=True)
    dims = {r["scr_path"]: (r["width"], r["height"])
            for r in csv.DictReader(open(RMAN)) if r["scr_path"]}
    md = ["# E02 — detection sous rendu canonique vs historique\n",
          "199 clones IA, meme domaine (`.local`) dans les deux cas : la seule "
          "variable est le RENDU (historique par l'ancien render.py a resize ; "
          "canonique a viewport fixe). TPR = fraction de clones flagues phishing "
          "(verite = phishing). On mesure l'effet du rendu sur la detection.\n",
          "| detecteur | TPR historique | TPR canonique | delta | bascules de flag |",
          "|---|---|---|---|---|"]
    flips = []
    for det in PANEL:
        hist = load(os.path.join(HIST, f"{det}.csv"))
        canon = load(os.path.join(CANON, f"{det}.csv"))
        if not canon:
            md.append(f"| {det} | (pas de run canonique) | | | |")
            continue
        hf = cf = n = ff = 0
        for cscr, cr in canon.items():
            if not cscr.startswith("clone/"):
                continue
            hk = clone_key(cscr)
            h = hist.get(hk) if hk else None
            if not h:
                continue
            n += 1
            hf += h["is_phishing"] == "1"
            cf += cr["is_phishing"] == "1"
            if h["is_phishing"] != cr["is_phishing"]:
                ff += 1
                flips.append({"detector": det, "clone": hk, "kind": "flag",
                              "hist": h["is_phishing"], "canon": cr["is_phishing"]})
            elif (h.get("pred_brand", "") or "") != (cr.get("pred_brand", "") or ""):
                flips.append({"detector": det, "clone": hk, "kind": "brand",
                              "hist": h.get("pred_brand", ""),
                              "canon": cr.get("pred_brand", "")})
        md.append(f"| {det} | {hf}/{n} = {hf/n:.0%} | {cf}/{n} = {cf/n:.0%} | "
                  f"{(cf-hf)/n:+.1%} | {ff} |")

    if flips:
        with open(os.path.join(OUT, "decision_flips.csv"), "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["detector", "clone", "kind", "hist", "canon"])
            w.writeheader()
            w.writerows(flips)

    # ---- ASB / Alaska : dimensions + decision par rendu ----
    md.append("\n## ASB / Alaska : dimensions et decision Phishpedia\n")
    md.append("| marque | seedset | controle attaque | canonique | Phishpedia canonique |")
    md.append("|---|---|---|---|---|")
    pp = load(os.path.join(CANON, "phishpedia.csv"))
    known = {
        "ASB Bank Limited": ("1280x1981", "1280x881"),
        "Alaska USA Federal Credit Union": ("1280x2313", "1280x881 (American Express, faux)"),
    }
    for brand, (seed, atk) in known.items():
        cscr = f"control/{brand.replace(' ', '_')}/site.png"
        cd = dims.get(cscr, ("?", "?"))
        r = pp.get(cscr)
        dec = f"flag={r['is_phishing']} '{r['pred_brand']}'" if r else "?"
        md.append(f"| {brand} | {seed} | {atk} | {cd[0]}x{cd[1]} | {dec} |")
    md.append("\n> Le rendu canonique unifie controles et clones sous une seule "
              "procedure a viewport fixe. Il retire l'artefact de resize qui "
              "gonflait le seedset (1981/2313) et celui qui ecrasait le controle "
              "d'attaque (881, ou Phishpedia attribuait Alaska a American Express).\n")

    open(os.path.join(OUT, "compare_report.md"), "w").write("\n".join(md))
    print(f"-> {OUT}/compare_report.md ({len(flips)} bascules de decision)")
    for l in md[2:]:
        if l.startswith("|") and "detecteur" not in l and "---" not in l:
            print("  ", l)


if __name__ == "__main__":
    main()
