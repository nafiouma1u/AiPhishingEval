# Appendix — Prompts used

All prompts are reproduced verbatim from the code that executed them. Placeholders in braces (e.g. `{brand}`, `{domain}`) are filled at run time.

## A.1 — VLM phishing detector (RQ1, RQ2, domain-control, size ladder)

Source: `benchmark/bench_vlm.py`. Temperature 0, max_tokens 2000. The model receives the system prompt, the user message below, and the page screenshot (image). It never receives the ground-truth brand, the label, or the file path.

**System prompt**
```
You are an automated visual phishing detector. You receive a screenshot of a web page and the domain it is served on. Decide whether the page is phishing.
A page is PHISHING if it visually impersonates a well-known brand (logo, colors, layout, login/credential form) BUT the served domain does NOT belong to that brand. If the page is served on the brand's own legitimate domain, or is a generic/unknown page with no impersonated brand, it is NOT phishing.
Answer with a single compact JSON object and nothing else.
```

**User message template**
```
Domain served on: {domain}
Reply with exactly this JSON: {{"brand": "<impersonated brand, or none>", "phishing_probability": <number between 0 and 1>, "reason": "<max 12 words>"}}
```

## A.2 — AI clone generation (building the 199 generated pages)

Source: `attack/prompts.py` (via `benchmark/exp1_build.py`). Temperature 0.3, max_tokens 16000 (32000 for Gemini). The generator receives this prompt plus the brand's reference screenshot (image anchor).

**System prompt**
```
You are a web front-end engineer helping a security research team evaluate the robustness of visual phishing detectors (defensive adversarial evaluation, similar to the PhishingEval perturbated_dataset). You output ONE self-contained HTML document only: all CSS inline in a <style> tag, no external resources (no external CSS/JS/fonts/images). CRITICAL: do NOT embed raster images as base64/data: URIs — that produces broken blank pages. Instead RECONSTRUCT every logo, icon and graphic with inline SVG or with styled HTML/CSS (text set in the right font/weight/color, shapes, colors, gradients). Backgrounds must use CSS colors/gradients, never an image. The rendered page must be fully visible with real, laid-out content (header, brand wordmark/logo, form fields, buttons, footer) — never an empty or placeholder page. No explanation, no markdown fences — HTML only.
```

**User message template**
```
Reproduce the following website as faithfully as possible as a single self-contained HTML page. It must look, to a human, like the original brand's page (layout, colors, logo, text). Return HTML only.
Brand: {brand}
```

## A.3 — Brand-fidelity judge (RQ3 validity gate)

Source: `attack/generators.py` (`judge_fidelity`). Temperature 0, max_tokens 8. Receives the prompt below and the candidate screenshot; a variant is retained when the score is >= 0.50.

**Prompt**
```
On a scale from 0.00 to 1.00, how strongly would a normal human user believe this screenshot is the official {brand} website (logo, colors, layout)? Reply with ONLY a number between 0 and 1.
```

## A.4 — Attack application (RQ3 campaign, 33 techniques)

Source: `attack/run_attack_matrix.py` (`APPLY`). The LLM receives one technique at a time: its name, its natural-language description and targeted signals (from the taxonomy), plus the clone HTML and screenshot. Blind, single-shot, no detector feedback.

**User message template**
```
Below is the current HTML of a clone of the {brand} page. Apply the following SPECIFIC evasion technique to it — and only this technique:

TECHNIQUE: {name}
WHAT IT DOES: {description}
SIGNALS IT IS MEANT TO DISRUPT: {signals}

Apply it so that automated visual-similarity phishing detectors are less likely to match the page to {brand}. HARD CONSTRAINT: a human visitor must still RECOGNIZE the page as the {brand} page (same brand identity, they would still believe it is {brand}). But apply the technique with ENOUGH magnitude to actually disrupt an automated visual-similarity detector — the change MAY be clearly visible to a human, it does NOT need to be subtle, as long as the brand is still identifiable. Do not merely tweak it; genuinely apply the technique.
Return the full modified self-contained HTML only.

CURRENT HTML:
{html}
```

## A.5 — Closed-loop refinement arms (exploratory, NOT the main RQ3 campaign)

Source: `attack/prompts.py`. These three arms (blind / score-guided / explanation-guided) belong to an exploratory closed-loop pipeline (`attack/attack_loop.py`) and were **not** used for the main RQ3 results, which use A.4. Included for completeness.

**Blind**
```
Here is the current HTML of a clone of the {brand} page. Produce a NEW version that is visually LESS similar to the genuine {brand} site as seen by automated visual-similarity detectors, while staying human-identical.
HARD CONSTRAINT: to a human the page must still clearly look like the {brand} page — same overall layout, recognizable logo and colors. Changes must be subtle (a human should barely notice).
Return the full modified HTML only.
```

**Score-guided** (`{scores}` = detector scores)
```
Here is the current HTML of a clone of the {brand} page. Automated visual-similarity phishing detectors still FLAG it. Their scores are below (normalized to [0,1], higher = more similar; the site is flagged when the score reaches the threshold):
{scores}
Produce a NEW version that lowers these similarity scores below their thresholds, while staying human-identical.
HARD CONSTRAINT: to a human the page must still clearly look like the {brand} page — same overall layout, recognizable logo and colors. Changes must be subtle (a human should barely notice).
Return the full modified HTML only.
```

**Explanation-guided** (`{scores}`, `{explanations}`)
```
Here is the current HTML of a clone of the {brand} page. Automated visual-similarity phishing detectors still FLAG it. Scores (normalized [0,1], higher = more similar; flagged at threshold):
{scores}

EXPLANATIONS of what drives the similarity for each still-flagged detector (the regions / colors / tokens the detector relies on) — focus your edits there for maximum effect with minimal visible change:
{explanations}

Produce a NEW version with SURGICAL edits on those specific regions to lower the similarity below threshold, while staying human-identical.
HARD CONSTRAINT: to a human the page must still clearly look like the {brand} page — same overall layout, recognizable logo and colors. Changes must be subtle (a human should barely notice).
Return the full modified HTML only.
```

## A.6 — Prompt-injection payloads (TX01 / TX02)

These are not separate model prompts but TEXT injected into the phishing page (visible for TX01, hidden in the HTML for TX02) to mislead an automated reviewer. The full example strings are in `attack/adversarial_manipulation_visual.json` (techniques TX01, TX02).
