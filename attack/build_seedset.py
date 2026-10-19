"""
Construit un petit jeu de depart pour les attaques adverses :
5 clones de phishing generes par IA que les 7 MEILLEURS detecteurs (par AUC sur
bench_full) detectent TOUS correctement.

Pourquoi ce critere : une attaque n'est concluante que si la cible etait
initialement detectee. Partir d'un clone deja rate par la moitie des detecteurs
rendrait toute "evasion" ininterpretable. Ici les 7 detecteurs sont unanimes ET
identifient la bonne marque, donc toute degradation observee apres perturbation
est imputable a l'attaque.

Selection :
  - groupe ai_* de bench_full (clones generes par LLM) ;
  - is_phishing=1 pour les 7 meilleurs detecteurs (5 VLM + Involution + Phishpedia) ;
  - marque correctement identifiee par les 7 ;
  - un echantillon par generateur au minimum (diversite du style de generation) ;
  - diversite sectorielle (paiement, banque, credit union, telecom, streaming) ;
  - marges de confiance elevees sur les deux detecteurs a seuil, pour que la
    cible soit difficile et non un cas limite.

Contenu produit, par echantillon :
  <Marque>/site.png       le CLONE IA — point de depart de l'attaque
  <Marque>/site.html      son HTML — ce que l'attaquant perturbe
  <Marque>/reference.png  la capture du VRAI site — ancrage de fidelite
                          (attack_loop.py -original_screenshot)

Usage :
  python build_seedset.py
"""
import os
import csv
import json
import shutil
from collections import OrderedDict

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
BENCH = os.path.join(REPO, "data", "bench_full")
OUT = os.path.join(HERE, "seedset_detected5")

# 7 meilleurs detecteurs par AUC sur bench_full (cf. final_summary.csv)
TOP7 = ["vlm_claude", "vlm_grok", "vlm_gpt", "vlm_gemini", "vlm_qwen",
        "involution", "phishpedia"]
THRESHOLDS = {"involution": 0.7, "phishpedia": 0.83}

# (groupe, marque, secteur) — un echantillon par generateur + diversite
# sectorielle, choisis parmi les candidats qui passent check_sample() ci-dessous.
SELECTION = [
    ("ai_claude", "PayPal", "payments"),
    ("ai_gemini", "ASB Bank Limited", "banking (Oceania)"),
    ("ai_gpt", "Alaska USA Federal Credit Union", "credit union (US)"),
    ("ai_grok", "Vodafone", "telecom"),
    ("ai_grok", "Netflix", "streaming"),
]
GEN_DIR = {"ai_claude": "claude", "ai_gemini": "gemini",
           "ai_gpt": "gpt", "ai_grok": "grok"}

# Sigles officiels : un detecteur qui repond "BMO" pour "Bank of Montreal" a
# raison. Sans cette table, une simple comparaison de chaines rejetterait des
# attributions correctes.
BRAND_ALIASES = {
    "bankofmontreal": {"bmo"},
    "bbtcorporation": {"bbt", "truist"},
    "asbbanklimited": {"asb", "asbbank"},
    "alaskausafederalcreditunion": {"alaskausa", "alaska"},
    "mtbankcoporation": {"mtbank"},
    "comcastcorporation": {"comcast", "xfinity"},
}


def _norm(x):
    return (x or "").strip().lower().replace(" ", "").replace(",", "") \
                    .replace(".", "").replace("&", "")


def brand_matches(true_brand, pred_brand):
    t, p = _norm(true_brand), _norm(pred_brand)
    if not p:
        return False
    if t == p or t.startswith(p) or p.startswith(t):
        return True
    return p in BRAND_ALIASES.get(t, set())


def check_sample(scr, brand, res):
    """Verifie le critere au lieu de le supposer : les 7 doivent flaguer ET
    attribuer la bonne marque. Renvoie la liste des manquements."""
    problems = []
    for d in TOP7:
        r = res[d].get(scr)
        if r is None:
            problems.append(f"{d}: absent des resultats")
            continue
        if r.get("is_phishing") != "1":
            problems.append(f"{d}: non detecte")
        if not brand_matches(brand, r.get("pred_brand")):
            problems.append(f"{d}: marque '{r.get('pred_brand')}' != '{brand}'")
    return problems


def main():
    labels = {r["scr_path"]: r for r in csv.DictReader(open(os.path.join(BENCH, "labels.csv")))}
    res = {d: {r["scr_path"]: r for r in
               csv.DictReader(open(os.path.join(BENCH, "results", f"{d}.csv")))}
           for d in TOP7}

    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)

    manifest = OrderedDict()
    manifest["name"] = "seedset_detected5"
    manifest["created"] = "2026-08-11"
    manifest["purpose"] = ("Attack seed set: 5 AI-generated phishing clones that ALL "
                           "of the 7 best detectors (by AUC on bench_full) flag as "
                           "phishing AND attribute to the correct brand. Any drop in "
                           "detection after perturbation is therefore attributable to "
                           "the attack, not to a pre-existing miss.")
    manifest["top7_detectors_by_auc"] = TOP7
    manifest["thresholds"] = THRESHOLDS
    manifest["source"] = "data/bench_full (696 samples)"
    manifest["selection_rule"] = ("all 7 detectors flag the sample AND attribute the correct brand (official acronyms accepted)")
    manifest["n_unanimous_candidates"] = None   # rempli plus bas
    manifest["samples"] = []

    # combien de clones IA remplissent le critere, pour situer les 5 choisis
    AI = {"ai_claude", "ai_gemini", "ai_gpt", "ai_grok"}
    unanimous = sum(1 for scr, lb in labels.items()
                    if lb["group"] in AI and not check_sample(scr, lb["brand"], res))
    manifest["n_unanimous_candidates"] = unanimous

    input_rows, label_rows = [], []
    for group, brand, sector in SELECTION:
        scr = f"{group}/{brand}/site.png"
        lb = labels[scr]
        problems = check_sample(scr, brand, res)
        if problems:
            raise SystemExit(f"{scr} ne remplit pas le critere : " + "; ".join(problems))
        sid = brand.replace("/", "-")
        dst = os.path.join(OUT, sid)
        os.makedirs(dst)

        shutil.copy2(os.path.join(BENCH, scr), os.path.join(dst, "site.png"))
        html = os.path.join(BENCH, group, brand, "site.html")
        if os.path.exists(html):
            shutil.copy2(html, os.path.join(dst, "site.html"))
        ref = os.path.join(REPO, "data", "multigen", GEN_DIR[group], "real", brand, "site.png")
        if os.path.exists(ref):
            shutil.copy2(ref, os.path.join(dst, "reference.png"))

        baseline = OrderedDict()
        for d in TOP7:
            r = res[d][scr]
            e = OrderedDict(flagged=r["is_phishing"] == "1",
                            pred_brand=r.get("pred_brand") or "")
            s = r.get("raw_score")
            if s not in ("", "None", None):
                e["raw_score"] = float(s)
                if d in THRESHOLDS:
                    e["margin_above_threshold"] = round(float(s) - THRESHOLDS[d], 4)
            baseline[d] = e

        manifest["samples"].append(OrderedDict(
            id=sid, brand=brand, sector=sector,
            generator=lb["generator"], group=group,
            domain=lb["domain"],
            clone_screenshot=f"{sid}/site.png",
            clone_html=f"{sid}/site.html" if os.path.exists(html) else None,
            real_reference_screenshot=f"{sid}/reference.png" if os.path.exists(ref) else None,
            source_in_bench_full=scr,
            detected_by_all_top7=True,
            baseline_top7=baseline))

        input_rows.append([brand, f"{sid}/site.png", lb["domain"]])
        label_rows.append([f"{sid}/site.png", brand, lb["generator"], group,
                           1, lb["domain"], scr])

    with open(os.path.join(OUT, "input.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["brand", "scr_path", "domain"])
        w.writerows(input_rows)
    with open(os.path.join(OUT, "labels.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["scr_path", "brand", "generator", "group", "expected_phishing",
                    "domain", "source_in_bench_full"])
        w.writerows(label_rows)
    with open(os.path.join(OUT, "manifest.json"), "w") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)

    # README
    with open(os.path.join(OUT, "README.md"), "w") as f:
        f.write("# seedset_detected5 — attack seed set\n\n")
        f.write(f"5 AI-generated phishing clones out of the **{unanimous}** that all "
                "7 best detectors flag correctly.\n\n")
        f.write("Chosen so that **the target was unambiguously detected before the "
                "attack**: the 7 detectors agree on the verdict *and* on the brand, "
                "so any post-perturbation drop is caused by the attack.\n\n")
        f.write("| brand | sector | generator | Phishpedia margin | Involution margin |\n")
        f.write("|---|---|---|---|---|\n")
        for s in manifest["samples"]:
            mp = s["baseline_top7"]["phishpedia"].get("margin_above_threshold")
            mi = s["baseline_top7"]["involution"].get("margin_above_threshold")
            f.write(f"| {s['brand']} | {s['sector']} | {s['generator']} | "
                    f"+{mp} | +{mi} |\n")
        f.write("\n## Per sample\n\n"
                "- `site.png` — the AI clone, **starting point of the attack**\n"
                "- `site.html` — its HTML, what the attacker perturbs\n"
                "- `reference.png` — screenshot of the **real** site, fidelity anchor\n\n"
                "## Files\n\n"
                "- `manifest.json` — full metadata + per-detector baseline "
                "(verdict, predicted brand, raw score, margin above threshold)\n"
                "- `input.csv` / `labels.csv` — same schema as the rest of the "
                "benchmark, so the set can be re-scored as-is\n\n"
                "## Re-score the set (sanity check)\n\n"
                "```bash\ncd ../../benchmark\n"
                "python run_all.py -input_csv=../attack/seedset_detected5/input.csv \\\n"
                "                  -input_folder=../attack/seedset_detected5 \\\n"
                "                  -results_dir=../attack/seedset_detected5/results\n```\n\n"
                "## Attack one target\n\n"
                "```bash\ncd ..\npython attack_loop.py \\\n"
                "  -original_screenshot=seedset_detected5/PayPal/reference.png \\\n"
                "  -brand=PayPal -domain=ai-generated-site.local\n```\n\n"
                "Rebuild: `python attack/build_seedset.py`\n")

    print(f"{unanimous} clones IA detectes ET correctement attribues par les 7 "
          f"-> {len(SELECTION)} retenus")
    for s in manifest["samples"]:
        mp = s["baseline_top7"]["phishpedia"].get("margin_above_threshold")
        mi = s["baseline_top7"]["involution"].get("margin_above_threshold")
        print(f"  {s['brand']:20s} {s['sector']:26s} {s['generator']:7s} "
              f"Pedia +{mp}  Invol +{mi}")
    print(f"-> {OUT}")


if __name__ == "__main__":
    main()
