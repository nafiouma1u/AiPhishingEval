# verdicts_consolidated.csv

Per-page phishing verdicts for the 11 evaluated configurations, restricted to the
two phishing subsets (AI-generated clones and real-world phishing). Benign pages
are excluded here by request.

5456 rows = 11 detectors × 496 pages (199 AI clones + 297 real phishing).

## Columns
| Field | Content |
|---|---|
| `page_id` | Page path; joins to `data/manifests/manifest_pages.csv` and `data/bench_full/labels.csv`. |
| `brand` | **True** brand (canonical target-list name), not the detector's predicted brand. |
| `subset` | `ai_generated` or `real_world_phishing`. |
| `detector` | One of 11: Phishpedia, **PhishIntention/DynaPhish** (one execution), Involution, VisualPhishNet, EMD, PhishZoo, VLM-Claude, VLM-GPT, VLM-Gemini, VLM-Grok, VLM-Qwen-7B. |
| `is_phishing` | Verdict actually returned: 1 = phishing, 0 = non-phishing. |
| `status` | `result_available` (a native score was produced) · `no_score` (no native score returned — **not** treated as benign, and **not** claimed to be an explicit abstention) · `error` (call failed: vlm_failed / api_error / screenshot_missing). |
| `run_id` | Execution the verdict comes from (see below). |

## run_id provenance
- `ref_single_run` — the six reference-based detectors, executed once on the
  benchmark. **PhishIntention/DynaPhish is a single execution** (DynaPhish was not
  run independently; its own functions are not measured). Reference verdicts are
  invariant to the served domain (proven 0/199 on the gated detectors), so they
  apply unchanged to the realistic-domain setting.
- `realistic_domain` — the five VLMs on the AI clones, served on a realistic
  look-alike domain (`secure-<brand>-login.com`).
- `bench_full_real` — the five VLMs on real-world phishing, served on the pages'
  real APWG domains (unchanged).

## Counts
- `status`: result_available 5181, no_score 275, error 0.
- `no_score` is dominated by PhishIntention/DynaPhish early non-scoring outputs
  (see CHANGELOG / final report: these are unexplained missing scores, not proven
  CRP exits).
