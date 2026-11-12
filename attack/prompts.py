"""
Gabarits de prompts pour la generation des sites.

Objectif de recherche : robustesse des detecteurs de phishing face a des sites
generes par IA. Contexte defensif / evaluation adversariale (comme le
perturbated_dataset du depot PhishingEval).

- reproduction : V0 (site original) -> V1 (clone fidele produit par l'IA).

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


def build_reproduce(brand):
    return REPRODUCE.format(brand=brand)
