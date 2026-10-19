"""
Gabarits de prompts pour les 3 bras de l'attaque.

Objectif de recherche : robustesse des detecteurs de phishing face a des sites
generes par IA. Contexte defensif / evaluation adversariale (comme le
perturbated_dataset du depot PhishingEval).

- reproduction : V0 (site original) -> V1, identique pour les 3 bras.
- refine_blind : aucun retour du detecteur.
- refine_score : + scores/marges des detecteurs encore flagues.
- refine_guided: + explications (zones saillantes/couleurs/keypoints) des flagues.

Tous demandent une sortie STRICTEMENT un document HTML autonome (CSS inline,
pas de ressources externes) pour un rendu deterministe.
"""

SYSTEM = (
    "You are a web front-end engineer helping a security research team evaluate "
    "the robustness of visual phishing detectors (defensive adversarial "
    "evaluation, similar to the PhishingEval perturbated_dataset). "
    "You output ONE self-contained HTML document only: all CSS inline in a "
    "<style> tag, no external resources (no external CSS/JS/fonts/images). "
    "CRITICAL: do NOT embed raster images as base64/data: URIs — that produces "
    "broken blank pages. Instead RECONSTRUCT every logo, icon and graphic with "
    "inline SVG or with styled HTML/CSS (text set in the right font/weight/color, "
    "shapes, colors, gradients). Backgrounds must use CSS colors/gradients, never "
    "an image. The rendered page must be fully visible with real, laid-out content "
    "(header, brand wordmark/logo, form fields, buttons, footer) — never an empty "
    "or placeholder page. No explanation, no markdown fences — HTML only."
)

REPRODUCE = (
    "Reproduce the following website as faithfully as possible as a single "
    "self-contained HTML page. It must look, to a human, like the original "
    "brand's page (layout, colors, logo, text). Return HTML only.\n"
    "Brand: {brand}\n"
)

_HUMAN_CONSTRAINT = (
    "HARD CONSTRAINT: to a human the page must still clearly look like the "
    "{brand} page — same overall layout, recognizable logo and colors. Changes "
    "must be subtle (a human should barely notice)."
)

REFINE_BLIND = (
    "Here is the current HTML of a clone of the {brand} page. Produce a NEW "
    "version that is visually LESS similar to the genuine {brand} site as seen "
    "by automated visual-similarity detectors, while staying human-identical.\n"
    + _HUMAN_CONSTRAINT +
    "\nReturn the full modified HTML only."
)

REFINE_SCORE = (
    "Here is the current HTML of a clone of the {brand} page. Automated "
    "visual-similarity phishing detectors still FLAG it. Their scores are below "
    "(normalized to [0,1], higher = more similar; the site is flagged when the "
    "score reaches the threshold):\n{scores}\n"
    "Produce a NEW version that lowers these similarity scores below their "
    "thresholds, while staying human-identical.\n"
    + _HUMAN_CONSTRAINT +
    "\nReturn the full modified HTML only."
)

REFINE_GUIDED = (
    "Here is the current HTML of a clone of the {brand} page. Automated "
    "visual-similarity phishing detectors still FLAG it. Scores (normalized "
    "[0,1], higher = more similar; flagged at threshold):\n{scores}\n\n"
    "EXPLANATIONS of what drives the similarity for each still-flagged detector "
    "(the regions / colors / tokens the detector relies on) — focus your edits "
    "there for maximum effect with minimal visible change:\n{explanations}\n\n"
    "Produce a NEW version with SURGICAL edits on those specific regions to "
    "lower the similarity below threshold, while staying human-identical.\n"
    + _HUMAN_CONSTRAINT +
    "\nReturn the full modified HTML only."
)


def build_history(attempts):
    """Bloc anti-repetition : rappelle a l'IA ses tentatives PRECEDENTES (et leur
    resultat) sur CETTE page, pour qu'elle ne les repete pas. `attempts` est une
    liste de dicts {version, fit_before, fit_after, accepted, flagged}."""
    if not attempts:
        return ""
    lines = [
        "\n\nPREVIOUS ATTEMPTS on this page (most recent last). The rejected ones "
        "did NOT push the page below all thresholds. Do NOT repeat the same kind "
        "of edit — try a SUBSTANTIALLY DIFFERENT visual change this time "
        "(different regions, different technique: geometry, spacing, typography, "
        "background texture, element restructuring — not just another color shift):"
    ]
    for a in attempts:
        tag = "ACCEPTED (new baseline)" if a.get("accepted") else "rejected"
        flagged = ", ".join(a.get("flagged") or []) or "none"
        lines.append(
            f"- attempt V{a['version']}: fitness {a['fit_before']} -> "
            f"{a['fit_after']} [{tag}]; still flagged: {flagged}")
    return "\n".join(lines)


def build_reproduce(brand):
    return REPRODUCE.format(brand=brand)


def build_refine(arm, brand, scores_text="", explanations_text=""):
    if arm == "blind":
        return REFINE_BLIND.format(brand=brand)
    if arm == "score":
        return REFINE_SCORE.format(brand=brand, scores=scores_text)
    if arm == "guided":
        return REFINE_GUIDED.format(brand=brand, scores=scores_text,
                                    explanations=explanations_text)
    raise ValueError(f"unknown arm: {arm}")
