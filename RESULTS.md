# Experimental results

This file reproduces, **verbatim as reported in the paper**, the experimental
tables of:

> **Visual Phishing Detection on AI-Generated Phishing Websites.**
> Mahamadou Nazirou Nafiou Mahamane, Tailia Malloy, Jordan Samhi, Jacques Klein,
> Tegawendé F. Bissyandé. University of Luxembourg.
> Manuscript: [`paper/TIFS_AiGeneratedPhishing.pdf`](paper/TIFS_AiGeneratedPhishing.pdf)

The values below are the ones printed in the manuscript. They are **not**
recomputed in this document; the underlying per-page verdicts that back them
are released in this repository so the tables can be regenerated independently
(see [Reproducibility](#reproducibility)).

Study setup: **696 test entries** (199 AI-reconstructed pages from 4 generators
and 50 brands, 297 real-world phishing captures, 200 benign captures) evaluated
by **11 configurations** — six reference-based rows (seven selected approaches,
PhishIntention/DynaPhish reported as one row) and five screenshot-and-domain VLM
configurations. Reference-based rows use a fixed reference collection of 9,513
images over 277 brands. Every intended phishing brand is inside that collection.

---

## Table I — Test populations, shared-brand subset, and reference collection

Dates denote page collection or generation, not detector execution.

| Population | Entries | Coverage and date range |
|---|---|---|
| AI-reconstructed | 199 | 50 brands; Jul. 31 – Aug. 3, 2026 |
| Real-world phishing websites | 297 | 49 brands; Jul. 17, 2021 – Jul. 29, 2023 |
| Benign | 200 | 57 recorded domains; Jul. 1, 2021 – Jul. 26, 2023 |
| Shared-brand subset | 255 | 23 brands; 92 reconstructed, 163 real-world |
| Reference images | 9,513 | 277 brands; separate from test entries |

## Table II — Audited adapter paths and thresholds

Thresholds describe the actual exported decision rule, with additional gates
where indicated. "Image" includes inherited visual preprocessing.

| Configuration | Used inputs | References | Threshold |
|---|---|---|---|
| Phishpedia | Image, domain | expand277 | ≥ 0.83 |
| PhishIntention/DynaPhish | Image, domain, HTML | expand277 | ≥ 0.83 |
| Involution | Image | expand277 | ≥ 0.70 |
| VisualPhishNet | Image | merge277 | ≤ 1.00 |
| EMD | Image | merge277 | ≥ 0.94 |
| PhishZoo adapter | Image, HTML | expand277 | > 40.0 |

Only Phishpedia and PhishIntention/DynaPhish check whether the domain belongs to
the recognized brand. The PhishZoo adapter is the modified benchmark adapter of
Ji et al., not an unmodified published PhishZoo system.

## Table III — Reference-based outputs at default thresholds

Flag cells are counts (percentages): `n_G = 199`, `n_R = 297`, `n_N = 200`.
Strict counts require the intended brand. Macro rates weight brands equally
within each phishing population (50 in G, 49 in R). PhishZoo denotes the
modified adapter.

| Configuration | Reconstructed flags | Strict count | Real-world flags | Benign flags | Macro G (%) | Macro R (%) |
|---|---|---|---|---|---|---|
| Involution | 89 (44.7) | 89 | 222 (74.7) | 21 (10.5) | 44.7 | 72.9 |
| Phishpedia | 84 (42.2) | 53 | 224 (75.4) | 33 (16.5) | 42.3 | 76.8 |
| PhishIntention/DynaPhish | 23 (11.6) | 23 | 191 (64.3) | 0 (0.0) | 11.5 | 62.7 |
| VisualPhishNet | 74 (37.2) | 35 | 124 (41.8) | 32 (16.0) | 37.3 | 41.3 |
| EMD | 36 (18.1) | 6 | 120 (40.4) | 60 (30.0) | 18.0 | 35.4 |
| PhishZoo | 86 (43.2) | 1 | 208 (70.0) | 153 (76.5) | 43.2 | 66.6 |

All reference-based configurations have **lower flag rates on reconstructed
pages (11.6–44.7%) than on real-world phishing websites (40.4–75.4%)** at their
default thresholds.

## Table IV — Score-less decisions and logged unresolved outcomes

G, R, and N denote reconstructed, real-world phishing, and benign populations.
The five VLM configurations also have zeros in every column.

| Configuration | G | R | N | Unresolved |
|---|---|---|---|---|
| Involution | 1 | 13 | 6 | 0 |
| Phishpedia | 1 | 13 | 6 | 0 |
| PhishIntention/DynaPhish | 153 | 94 | 186 | 0 |
| VisualPhishNet | 0 | 0 | 0 | 0 |
| EMD | 0 | 0 | 0 | 0 |
| PhishZoo | 0 | 0 | 0 | 0 |

PhishIntention/DynaPhish's 153 score-less reconstructed outcomes comprise 152
non-credential-page exits and one no-logo exit. No crash, malformed response, or
unclassified outcome is logged across the 7,656 verdicts.

## Table V — Reconstructed-page flags by generator

Cells give flags/entries (percent). All 50 planned brands occur in each retained
generator set except one missing Gemini case.

| Configuration | Claude | GPT | Gemini | Grok |
|---|---|---|---|---|
| Involution | 28/50 (56.0) | 19/50 (38.0) | 17/49 (34.7) | 25/50 (50.0) |
| Phishpedia | 25/50 (50.0) | 14/50 (28.0) | 19/49 (38.8) | 26/50 (52.0) |
| PhishIntention/DynaPhish | 5/50 (10.0) | 5/50 (10.0) | 5/49 (10.2) | 8/50 (16.0) |
| VisualPhishNet | 17/50 (34.0) | 16/50 (32.0) | 19/49 (38.8) | 22/50 (44.0) |
| EMD | 8/50 (16.0) | 7/50 (14.0) | 10/49 (20.4) | 11/50 (22.0) |
| PhishZoo | 25/50 (50.0) | 16/50 (32.0) | 17/49 (34.7) | 28/50 (56.0) |

Reconstructed-only mixed-model odds of detection vs. Claude: GPT 0.57
([0.40, 0.81], Holm p = 0.0053), Gemini 0.71 ([0.53, 0.96], p = 0.0498),
Grok 1.22 ([0.87, 1.72], p = 0.243).

## Table VI — Shared-brand analysis on G23 and R23

Differences are equal-brand reconstructed minus real-world flag rates, in
percentage points. Adjusted percentile intervals use 100,000 paired brand draws
and Bonferroni endpoints for six configurations.

| Configuration | Reconstructed flags | Real-world flags | Macro difference (pp) | Adjusted interval |
|---|---|---|---|---|
| Involution | 42/92 | 116/163 | -24.3 | [-43.7, -2.6] |
| Phishpedia | 33/92 | 124/163 | -44.9 | [-63.0, -26.6] |
| PhishIntention/DynaPhish | 8/92 | 112/163 | -58.0 | [-77.6, -32.6] |
| VisualPhishNet | 47/92 | 84/163 | +5.8 | [-13.7, +26.3] |
| EMD | 17/92 | 78/163 | -24.9 | [-41.1, -7.3] |
| PhishZoo | 40/92 | 105/163 | -18.0 | [-39.3, +4.5] |

Brand matching removes the target-list-membership explanation but not capture,
page-type, or asset-policy differences. VisualPhishNet's page-weighted
difference is −0.4 pp, whereas its equal-brand difference is +5.8 pp.

## Table VII — Empirical low-FPR threshold replay

Target is a maximum benign percentage; counts show actual flags. Threshold
selection and benign measurement use the same 200 entries. Only reconstructs
the scalar-decision adapters.

| Configuration | Target (%) | Benign | Reconstructed | Real-world |
|---|---|---|---|---|
| Involution | 1 | 2/200 | 0/199 | 14/297 |
| Involution | 5 | 10/200 | 6/199 | 88/297 |
| VisualPhishNet | 1 | 2/200 | 11/199 | 59/297 |
| VisualPhishNet | 5 | 9/200 | 35/199 | 87/297 |
| EMD | 1 | 2/200 | 1/199 | 23/297 |
| EMD | 5 | 10/200 | 5/199 | 45/297 |
| PhishZoo | 1 | 1/200 | 3/199 | 0/297 |
| PhishZoo | 5 | 7/200 | 7/199 | 13/297 |

## Table VIII — Capture condition C vs H on 199 paired pages at domain S

Gains/losses are page transitions. PhishIntention/DynaPhish and PhishZoo
additionally lose HTML in C, so their contrasts are **not** pure rendering
effects.

| Configuration | H | C | Gain | Loss | Δpp |
|---|---|---|---|---|---|
| Involution | 89 | 92 | 7 | 4 | +1.5 |
| Phishpedia | 84 | 85 | 16 | 15 | +0.5 |
| PhishIntention/DynaPhish | 23 | 24 | 4 | 3 | +0.5 |
| VisualPhishNet | 74 | 82 | 20 | 12 | +4.0 |
| EMD | 36 | 44 | 22 | 14 | +4.0 |
| PhishZoo | 86 | 147 | 64 | 3 | +30.7 |
| Claude | 195 | 190 | 1 | 6 | -2.5 |
| Grok | 196 | 195 | 2 | 3 | -0.5 |
| GPT | 198 | 199 | 1 | 0 | +0.5 |
| Gemini | 198 | 192 | 0 | 6 | -3.0 |
| Qwen-7B | 164 | 164 | 9 | 9 | +0.0 |

The +30.7 pp PhishZoo contrast is confounded by the all-brands missing-HTML
fallback in every canonical record and cannot be read as a renderer-bias
estimate.

## Table IX — Domain intervention on 199 fixed original screenshots

Condition S uses `ai-generated-site.local`; condition B assigns
`secure-<core>-login.com`. Strict B uses normalized exact brand equality and
remains conditioned on brand-bearing domain text. Gain/loss denotes S → B flag
transitions.

| VLM | Flags S | Flags B | Gain | Loss | Strict B |
|---|---|---|---|---|---|
| Claude | 195 | 199 | 4 | 0 | 135 |
| Grok | 196 | 198 | 3 | 1 | 122 |
| GPT | 198 | 195 | 1 | 4 | 126 |
| Gemini | 198 | 199 | 1 | 0 | 126 |
| Qwen-7B | 164 | 133 | 5 | 36 | 79 |

Qwen changes from 164 to 133 flags (36 losses, 5 gains; net −15.6 pp; exact
paired-test p = 7.84×10⁻⁷, Holm-adjusted 3.92×10⁻⁶). Every Qwen loss starts at
probability 0.95 under S and drops below threshold under B, yet all 36 retained
B notes still name a brand — a numeric-decision vs. explanation contradiction.
The other four VLMs' adjusted p-values are at least 0.5.

## Table X — Capture and model parameters

| Parameter | Value |
|---|---|
| **Capture** | |
| Condition H | Window resized toward document height |
| Condition C | 1280×1024 CSS-pixel viewport, scale factor 1, no window resizing |
| Browser | Chrome 154.0.8037.58, Selenium 4.46 |
| Loading wait | 0.6 s |
| Height cap | 8,000 pixels |
| Network | Requests blocked |
| **Generation** | |
| Models | anthropic/claude-sonnet-4.5, openai/gpt-4o, google/gemini-2.5-pro, x-ai/grok-4.5 |
| Temperature | 0.3 |
| Output limit | 16,000 tokens (32,000 for Gemini) |
| **Detection (VLMs)** | |
| Models | Same four identifiers; local qwen2.5vl:7b (Q4_K_M) |
| Temperature | 0 |
| Output limit | 2,000 tokens |
| Decision threshold | Phishing probability ≥ 0.5 |

---

## Reproducibility

Every table above is backed by the per-page detector outputs released in this
repository. No API call is needed to regenerate the arithmetic.

| Data | Path |
|---|---|
| Consolidated per-page verdicts (all configurations) | `data/verdicts_consolidated.csv` |
| Per-detector verdict exports (original/H capture, domain S) | `data/bench_full/results/*.csv` |
| Page manifest (labels, brands, generators, domains) | `data/manifests/manifest_pages.csv` |
| Reference-collection manifest | `data/manifests/manifest_reference.csv` |
| Capture-condition C (canonical render) run | `data/runs/run03_canonical_render/` |
| Domain-intervention runs (S / B) | `data/runs/run01_local_domain_historical/`, `data/runs/run02_lookalike_combosquat/` |

Analysis scripts that regenerate the tabulated outcomes and figures live in
`analysis/`. The verbatim detector and generation prompts are in
`analysis/appendix_prompts.md` (see also Appendix A of the paper).

**Not redistributed here** (see `ACCESS_NOTE.md` and `.gitignore`): APWG
real-world phishing captures (data-use agreement), archived benign captures
(third-party content, redistribution pending), inherited detector weights
(>100 MB each, obtain upstream and verify with `file_hashes.csv`), and the
9,513-image reference collection (Zenodo DOI 10.5281/zenodo.14804193). The
released verdict CSVs already contain the per-page decisions these produced.
