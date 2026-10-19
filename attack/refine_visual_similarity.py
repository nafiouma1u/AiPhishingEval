"""
Derive, depuis attack/adversarial_manipulation.json (taxonomie complete, 153
techniques), une version RAFFINEE ne gardant que les manipulations qui visent
les detecteurs a SIMILARITE VISUELLE : ceux qui raisonnent sur l'URL/domaine,
la capture d'ecran ou le logo — c.-a-d. exactement la famille evaluee dans
bench_full (Phishpedia, PhishIntention, VisualPhishNet, EMD, PhishZoo,
Involution, et les VLM).

Critere de selection (reproductible, applique sur `targeted_detectors_or_signals`
et `category`) :
  GARDER si la technique cible au moins un signal de l'une de ces familles :
    - LOGO           logo, brand classification/reference/matching, region
                     proposal, shape descriptor, keypoint, template
    - SCREENSHOT     screenshot/capture similarity, visual embedding, vision
                     network (CNN/ViT/Swin), differentiable vision, histogram,
                     dominant color, contrast, pixel, layout
    - OCR            texte lu DANS la capture (OCR, text-logo)
    - URL/DOMAIN     porte domaine des detecteurs visuels (lexical URL, domain
                     reputation, brand-domain lists, TLD, WHOIS, homoglyph...)
  EXCLURE tout le reste : attaques purement HTML/DOM, JavaScript-runtime,
  cloaking/livraison, fingerprinting, clickjacking, et attaques feature-space /
  ML-space sur classifieurs tabulaires (non deployables telles quelles et sans
  rapport avec la similarite visuelle).

Chaque technique gardee recoit un champ `relevant_benchmark_detectors` : les
detecteurs de bench_full qu'elle peut degrader, deduits des signaux vises.

Sorties (a cote de l'original) :
  adversarial_manipulation_visual.json     taxonomie raffinee
  refine_report.txt                        journal des inclusions/exclusions

Usage :
  python refine_visual_similarity.py
"""
import os
import re
import json
from collections import Counter, OrderedDict

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "adversarial_manipulation.json")
OUT = os.path.join(HERE, "adversarial_manipulation_visual.json")
REPORT = os.path.join(HERE, "refine_report.txt")

# --- familles de signaux -> motifs (minuscule, sous-chaine) --------------------
FAMILIES = {
    # NB : "brand extraction" est volontairement absent — c'est l'extraction
    # TEXTUELLE du nom de marque (footer/copyright/title), pas la reconnaissance
    # du logo ; l'inclure ferait passer des manips DOM (T048/T053/T061).
    "logo": ["logo", "brand classification", "brand reference", "brand detector",
             "brand matching", "region proposal", "shape descriptor", "keypoint",
             "template", "image matching", "nearest-neighbor"],
    # "visual analysis" / "visual-detection" retires : trop vagues, capturaient
    # un clickjacking (T117) et une suppression de formulaire (T051).
    "screenshot": ["screenshot", "capture similarity", "visual embedding",
                   "visual similarity", "vision network", "cnn", "vit", "swin",
                   "differentiable vision", "histogram", "dominant color",
                   "color histogram", "contrast", "pixel", "layout",
                   "global similarity", "logo embedding"],
    "ocr": ["ocr", "text-based logo", "text-logo", "text logo"],
    "url_domain": ["lexical url", "lexical-distance", "url token", "url n-gram",
                   "url parser", "url classifier", "intra-url", "domain reputation",
                   "brand-domain", "brand domain", "known-domain", "visible-domain",
                   "whois", "tld", "string similarity", "exact brand",
                   "exact-match", "exact matching", "brand matching",
                   "character/token", "character ratios", "known-domain lists"],
}

# signaux qui, meme s'ils matchent un motif, ne relevent PAS de la similarite
# visuelle (evite les faux positifs : "object ratio", "image counts" sont des
# features HTML, pas la vision).
FALSE_POSITIVE_SIGNALS = {
    "object ratio", "image counts", "favicon consistency",
    "external-resource ratio", "favicon/icon features", "layout analysis",
    "simplified layout analysis",
}

# categorie -> exclue d'office (livraison / DOM / ML-space), sauf si un signal
# visuel explicite est present.
HARD_EXCLUDE_CATEGORIES = {
    "Cloaking", "JavaScript_runtime", "Clickjacking", "Feature_space",
    "Preprocessing_space", "Preprocessing_or_feature_space", "Multi_space",
}

# detecteurs de bench_full concernes par chaque famille de signal
# Extensions ajoutees par nous (injection de prompt ciblant les detecteurs
# VLM/LLM) : forcees dans le jeu raffine meme si elles ne ciblent pas la
# similarite visuelle au sens strict, car ce sont des attaques de l'experience.
EXTENSION_IDS = {"TX01", "TX02", "TX03"}
EXTENSION_DETECTORS = {"TX02": ["VLM"],
                       "TX03": ["VLM", "Phishpedia", "PhishIntention", "Involution"]}

FAMILY_TO_DETECTORS = {
    "logo": ["phishpedia", "phishintention", "involution", "phishzoo"],
    "screenshot": ["visualphishnet", "emd", "vlm"],
    "ocr": ["phishintention", "phishzoo", "vlm"],
    "url_domain": ["phishpedia", "phishintention", "involution"],
}
DET_LABEL = {"phishpedia": "Phishpedia", "phishintention": "PhishIntention",
             "involution": "Involution", "phishzoo": "PhishZoo",
             "visualphishnet": "VisualPhishNet", "emd": "EMD", "vlm": "VLM"}


NATIVE_VISUAL_CATS = ("Visual", "Visual_and_HTML", "Temporal_visual",
                      "URL_and_domain")


def signal_families(signals):
    """Familles visuelles touchees par la liste de signaux d'une technique."""
    fams = set()
    for raw in signals:
        s = raw.strip().lower()
        if s in FALSE_POSITIVE_SIGNALS or "tabular" in s:
            continue  # classifieurs tabulaires = ML-space, pas de similarite visuelle
        for fam, pats in FAMILIES.items():
            if any(p in s for p in pats):
                fams.add(fam)
    return fams


def deployable(tech):
    """Attaque servie sur un vrai site (problem-space), pas ML-/preprocessing-space.

    Les categories visuelles natives sont deployables par construction ; pour les
    autres on exige un espace 'problem-space' (ecarte T058 destructive/preprocessing,
    T149-T151 ML-space)."""
    if tech["category"] in NATIVE_VISUAL_CATS:
        return True
    sp = tech.get("adversarial_space", "").lower()
    return "problem-space" in sp or "problem space" in sp


def keep(tech):
    """(garder?, familles, raison)."""
    if tech["id"] in EXTENSION_IDS:
        fams = signal_families(tech.get("targeted_detectors_or_signals", []))
        return True, fams, "extension technique (injection de prompt VLM/LLM), force-included"
    cat = tech["category"]
    fams = signal_families(tech.get("targeted_detectors_or_signals", []))
    if cat in NATIVE_VISUAL_CATS:
        if not fams:
            fams = {"screenshot"} if cat != "URL_and_domain" else {"url_domain"}
        return True, fams, f"categorie {cat}"
    if not fams:
        return False, set(), "aucun signal de similarite visuelle"
    if not deployable(tech):
        return False, fams, ("signal visuel mais espace non deployable "
                             f"({tech.get('adversarial_space','?')})")
    if cat in HARD_EXCLUDE_CATEGORIES:
        return True, fams, ("signal visuel: " + ", ".join(sorted(fams))
                            + f" (categorie {cat} mais deployable)")
    return True, fams, "signal visuel: " + ", ".join(sorted(fams))


def detectors_for(fams):
    dets = []
    for f in ("logo", "screenshot", "ocr", "url_domain"):
        if f in fams:
            for d in FAMILY_TO_DETECTORS[f]:
                if d not in dets:
                    dets.append(d)
    order = ["phishpedia", "phishintention", "involution", "visualphishnet",
             "emd", "phishzoo", "vlm"]
    return [DET_LABEL[d] for d in order if d in dets]


def main():
    data = json.load(open(SRC))
    kept, dropped = [], []
    for t in data["techniques"]:
        ok, fams, why = keep(t)
        (kept if ok else dropped).append((t, fams, why))

    # --- techniques raffinees
    out_tech = []
    for t, fams, why in kept:
        nt = OrderedDict(t)
        nt["visual_signal_families"] = sorted(fams)
        nt["relevant_benchmark_detectors"] = (
            EXTENSION_DETECTORS.get(t["id"]) or detectors_for(fams))
        nt["_selection_reason"] = why
        out_tech.append(nt)

    kept_ids = {t["id"] for t, _, _ in kept}
    kept_sources = set()
    for t, _, _ in kept:
        kept_sources.update(t.get("sources", []))

    # --- methodes de generation encore pertinentes (au moins une source commune,
    #     ou explicitement visuelle : logo / URL / vision)
    VIS_METHOD = re.compile(r"logo|url|vision|fgsm|pgd|carlini|gan|gradient|visual",
                            re.I)
    out_methods = [m for m in data["generation_or_search_methods"]
                   if VIS_METHOD.search(m.get("name", "") + " " + m.get("description", ""))
                   or (set(m.get("sources", [])) & kept_sources)]

    # --- etudes encore citees
    out_studies = [s for s in data["primary_studies"]
                   if s.get("paper_id") in kept_sources]

    # --- metadata
    md = OrderedDict(data["metadata"])
    md["title"] = ("Taxonomy of Adversarial Manipulations against "
                   "Visual-Similarity Phishing Detectors")
    md["derived_from"] = ("adversarial_manipulation.json (full taxonomy, "
                          f"{len(data['techniques'])} techniques)")
    md["refinement_date"] = "2026-08-11"
    md["objective"] = ("Subset of the full taxonomy retaining only manipulations "
                       "that target detectors reasoning over the URL/domain, the "
                       "rendered screenshot, or the logo — the family evaluated in "
                       "bench_full (Phishpedia, PhishIntention, VisualPhishNet, "
                       "EMD, PhishZoo, Involution, VLMs).")
    md["selection_criteria"] = {
        "kept_if": "technique targets a LOGO, SCREENSHOT/visual-embedding, OCR, "
                   "or URL/DOMAIN signal (see families below)",
        "families": {k: v for k, v in FAMILIES.items()},
        "excluded": "pure HTML/DOM tricks, JavaScript-runtime evasion, "
                    "cloaking/delivery and crawler fingerprinting, clickjacking, "
                    "and feature-space / ML-space attacks on tabular classifiers",
    }
    md["number_of_techniques"] = len(out_tech)
    md["number_of_techniques_dropped"] = len(dropped)
    md["number_of_generation_or_search_methods"] = len(out_methods)
    md["number_of_referenced_primary_studies"] = len(out_studies)
    md["distribution_by_category"] = dict(
        sorted(Counter(t["category"] for t, _, _ in kept).items(),
               key=lambda kv: -kv[1]))
    md["distribution_by_targeted_detector"] = dict(
        sorted(Counter(d for nt in out_tech
                       for d in nt["relevant_benchmark_detectors"]).items(),
               key=lambda kv: -kv[1]))
    md["added_fields_per_technique"] = [
        "visual_signal_families", "relevant_benchmark_detectors",
        "_selection_reason"]

    refined = OrderedDict()
    refined["metadata"] = md
    refined["techniques"] = out_tech
    refined["generation_or_search_methods"] = out_methods
    refined["primary_studies"] = out_studies
    json.dump(refined, open(OUT, "w"), indent=2, ensure_ascii=False)

    # --- rapport
    with open(REPORT, "w") as f:
        f.write(f"Refinement of adversarial_manipulation.json\n")
        f.write(f"kept {len(kept)} / {len(data['techniques'])} techniques, "
                f"dropped {len(dropped)}\n\n")
        f.write("=== KEPT ===\n")
        for t, fams, why in kept:
            f.write(f"  {t['id']} [{t['category']}] {t['name']}  "
                    f"-> {sorted(fams)}  ({why})\n")
        f.write("\n=== DROPPED ===\n")
        for t, fams, why in dropped:
            f.write(f"  {t['id']} [{t['category']}] {t['name']}  ({why})\n")

    print(f"kept {len(out_tech)} / {len(data['techniques'])} techniques  |  "
          f"{len(out_methods)} methods  |  {len(out_studies)} studies")
    print("par categorie:", md["distribution_by_category"])
    print("par detecteur:", md["distribution_by_targeted_detector"])
    print(f"-> {OUT}")
    print(f"-> {REPORT}")


if __name__ == "__main__":
    main()
