# Benchmark — detector robustness on AI-generated phishing websites

This directory turns PhishingEval into a unified test bench: each visual
detection technique receives the **screenshots** of AI-generated phishing sites
and produces, in a common format:

1. a **phishing verdict** (0/1) with a **calibrated confidence** in %;
2. if phishing: the **targeted brand** with an **identification confidence**;
3. the **processing time** (setup, inference, time per capture).

## Covered techniques

| Technique | Conda env | Input | Native score |
|---|---|---|---|
| Phishpedia | `env_phishpedia` | screenshot | logo cosine similarity (Siamese) |
| PhishIntention | `env_phishintention` | screenshot (+ html if available) | logo cosine similarity (Siamese+OCR) |
| VisualPhishNet | `env_visualphishnet` | screenshot | whole-screenshot L2 distance |
| EMD | `env_emd` | screenshot | EMD similarity (colors/positions) |
| PhishZoo | `env_phishzoo` | screenshot (+ html if available) | ratio of matched SIFT keypoints |
| Involution | `env_involution` | screenshot | cropped-logo cosine similarity (RedNet) |
| DynaPhish | — | — | **not executable** (environment cannot be reinstalled, see root README) |

Five **VLMs** are evaluated in addition to the six historical techniques, with
the same output schema (`bench_vlm.py`): four remote models through OpenRouter
(Claude Sonnet 4.5, GPT-4o, Gemini 2.5 Pro, Grok 4.5) and **one local model**,
`qwen2.5vl:7b` served by Ollama.

```bash
# Remote VLM (default)
python bench_vlm.py -input_csv=... -input_folder=... -output_csv=... -model=openai/gpt-4o
# Local VLM: Ollama's OpenAI-compatible API, no cost, no data leaves the machine
python bench_vlm.py -input_csv=... -input_folder=... -output_csv=results/vlm_qwen.csv \
                    -provider=ollama
```

The `ollama` provider reuses **exactly** the same prompt, parsing and token
accounting as the remote models, so the comparison is direct. `vlm_qwen` is a
`DIRECT_RUN` in `build_bench_full.py` — scored directly on `bench_full`, never
re-merged from the source folders, which do not contain it.

## Consolidated set: `data/bench_full/`

The whole benchmark lives in **one folder**, built by `build_bench_full.py` from
the six separately assembled sets. No detector is re-run: the already-computed
results are merged and the `scr_path` fields rewritten.

| group | n | expected | source |
|---|---|---|---|
| `ai_claude` | 50 | phishing | `data/multigen/claude` |
| `ai_gemini` | 49 | phishing | `data/multigen/gemini` |
| `ai_gpt` | 50 | phishing | `data/multigen/gpt` |
| `ai_grok` | 50 | phishing | `data/multigen/grok` |
| `real_phish` | 297 | phishing | `data/realphish_intl` (APWG) |
| `benign` | 200 | benign | `data/benign_v2` (web.archive) |
| **total** | **696** | 496 phishing / 200 benign | |

```bash
python build_bench_full.py                # copies the images (~300 MB)
python build_bench_full.py -mode=symlink  # symbolic links, 0 duplicated byte

# evaluations, all on the same folder:
python eval_matrix.py -labels=../data/bench_full/labels.csv \
                      -results=../data/bench_full/results -out_dir=../data/bench_full
python fpr_eval.py    -labels=../data/bench_full/labels.csv \
                      -results_dir=../data/bench_full/results -out_dir=../data/bench_full

# re-run a detector on the whole set:
python run_all.py -input_csv=../data/bench_full/input.csv \
                  -input_folder=../data/bench_full \
                  -results_dir=../data/bench_full/results
```

### Final summary table + figure

```bash
python final_summary.py                  # -> data/bench_full/
```

Produces `final_summary.csv`, `final_summary.md` and `fig_final.pdf` / `.png`.
Everything is **recomputed from `bench_full`**, nothing is hard-coded: re-run it
after any change of threshold or results.

The figure has two panels sharing the same row order (decreasing AUC):
horizontal bars for the three rates, then AUC as points with the chance line at
0.50, which makes the detectors *below* the diagonal visible at a glance.
Grayscale palette + hatching (`paper_figures.py` chart style): this is the
black-and-white print / full color-blindness case where texture is the
legitimate secondary encoding, and hatching is reserved for the FPR — the only
series where a high value is bad.

`labels.csv` keeps the traceability to the source set (`source`,
`source_scr_path`), and `results/_provenance.json` keeps the metadata
(times, thresholds) of each source run. The 50 legitimate reference pages
present in each `multigen/<gen>/real/` folder are not reused: identical from one
generator to the next, they duplicate the benign v2 set.

## Calibrated confidences

Each technique has its own native score (similarity 0–1, ratio 0–100, distance…)
and its own decision threshold. To compare them, `phishing_confidence` is a
**sigmoid centered on the technique's decision threshold**: score at the
threshold → 50%, well above → close to 100%. The raw native score (`raw_score`)
is always kept in the CSVs for your own analyses. `brand_confidence` is the
normalized [0..1] native similarity of the matched logo/screenshot to the
predicted brand.

## Usage

```bash
# 1. Drop the screenshots (png) of the AI-generated sites, e.g.:
#    data/ai_generated/PayPal/site1.png  (one folder per targeted brand)
#    If the generated HTML is available, place it next to it: site1.html

# 2. Build the input CSV
cd PhishingEval/benchmark
python make_input_csv.py -input_folder=../data/ai_generated -brand_from_folder

# 3. Run the six techniques + the summary
python run_all.py -input_csv=../data/ai_generated/input.csv \
                  -input_folder=../data/ai_generated

# (optional) a subset:
python run_all.py -input_csv=... -input_folder=... -techniques=phishpedia,emd

# (optional) regenerate only the summary
python summarize.py
```

## Outputs (`benchmark/results/`)

- `<technique>.csv` — one row per capture:
  `scr_path, true_brand, is_phishing, phishing_confidence, raw_score,
  pred_brand, brand_confidence, time_seconds, note`
  (`pred_brand` is only filled when `is_phishing=1`; the note holds the best
  match even when the verdict is benign)
- `<technique>_meta.json` — setup/inference times, threshold, score type
- `timings.json` — wall-clock times measured by the orchestrator
- `summary.csv` / `summary.md` — final comparison table
- `logs/<technique>.log` — full output of each script

## Default thresholds (adjustable via each `bench_*.py`'s `-threshold`)

| Technique | Threshold | Meaning |
|---|---|---|
| Phishpedia / PhishIntention | 0.83 | similarity ≥ threshold ⇒ phishing |
| Involution | **0.70** | similarity ≥ threshold ⇒ phishing |
| EMD | **0.94** | similarity ≥ threshold ⇒ phishing |
| PhishZoo | 40 | SIFT ratio > threshold ⇒ phishing |
| VisualPhishNet | 1.0 | distance ≤ threshold ⇒ phishing |

These are the upstream values — see the next section for their exact provenance,
and why Involution and EMD had to be corrected.

### Where the original thresholds are actually defined (fixed 2026-08-05)

Two detectors — EMD and Involution — have an `eval_*.py` that **emits no
verdict**: it only writes a similarity score (`pred_score`, `pred_value`). The
decision threshold is then defined **only in the `code/analyze/` notebooks**, and
the benchmark had been using wrong values:

| detector | original threshold | source | value used before | fixed |
|---|---|---|---|---|
| Phishpedia | 0.83 | `phishintention_eval(siamese_ts=0.83)` | 0.83 | — |
| PhishIntention | 0.83 | `eval_phishintention.py:515` | 0.83 | — |
| VisualPhishNet | 1 | `eval_visualphishnet.py:175` (`ts = 1`) | 1.0 | — |
| PhishZoo | 40 | `eval_phishzoo.py:264` + notebook | 40 | — |
| **EMD** | **0.94** | `analyze_emd.ipynb` (`pred_score >= 0.94`) | **0.6** | ✅ |
| **Involution** | **0.7** | `analyze_involution.ipynb` (`pred_value >= 0.7`) | **0.83** | ✅ |

The `emd_ = 0.6` in `eval_emd.py:141` is **dead code**: the `if emd > emd_:` test
is commented out (line 200), and the `#[0.94]` comment on the same line points to
the real value. Involution's 0.83 was in fact Phishpedia's threshold, copied by
mistake.

Effect of the fix on `bench_full`:

| | before | after (original threshold) |
|---|---|---|
| EMD | TPR 91.7% / FPR **97.0%** | TPR 32.3% / FPR **30.0%** |
| Involution | TPR **34.7%** / FPR 9.5% | TPR **62.7%** / FPR 10.5% |

So "EMD flags everything" was an artifact of our threshold, not a property of the
method; and Involution was **clearly underrated**. The AUCs are unchanged
(threshold-independent): EMD 0.529, Involution 0.806.

The verdicts were regenerated by `rethreshold.py`, which recomputes the decision
columns from `raw_score` without re-running the detector. The method was
**validated against a real re-run** of Involution at 0.7: `is_phishing`,
`raw_score` and `pred_brand` identical on all 696 rows.

> **Threshold provenance (to state on publication).** These decision thresholds
> are set in the benchmark layer (`bench_*.py`) and passed as arguments to the
> **original** PhishingEval classification functions (e.g.
> `phishpedia_classifier_logo(ts=...)`), whose code is byte-identical to upstream
> (verified). The detection **algorithm** is therefore authentic; the **operating
> point** is a benchmark parameter, consistent with the PhishingEval paper's
> values. For a threshold-independent evaluation, use ROC-AUC (see `exp1_eval.py`).

### PhishZoo: corrected normalization

The published PhishZoo score is `matchNum * 100 / num_logo_descriptors`
(`eval_phishzoo.py:204`), with a Lowe ratio test of **0.9**. Two consequences
measured on the 200 benign pages: target-list logos with only **one** SIFT
descriptor (`Luno||7.png`) mechanically reach a ratio of 100, and at a Lowe ratio
of 0.9 the test rejects almost no random match (an Apple logo gets 89 matches out
of 112 against an unrelated Amazon capture). Published result: **100% FPR** and
**AUC 0.31**, i.e. a score *anti-correlated* with ground truth.

`bench_phishzoo_fast.py` exposes three guards, on by default: `-min_logo_kp=20`
(rejects logos whose denominator is too small — 2.7% of logos, no brand lost),
`-min_match_kp=4` (absolute minimum number of matches) and `-lowe_ratio=0.8`
(Lowe's recommendation). `-min_logo_kp=0 -min_match_kp=0 -lowe_ratio=0.9`
reproduces the published behavior exactly, to be used for the "as published" row.

Measured on the 696 `bench_full` samples:

| | AUC | TPR | benign FPR |
|---|---|---|---|
| PhishZoo published | 0.306 | 90.5% | 100% |
| PhishZoo corrected | 0.412 | 59.3% | 76.5% |

**Only the corrected version is kept** in `bench_full/results/phishzoo.csv`; the
published version is archived in
`bench_full/results/_archive/phishzoo_as_published.csv` and remains
reconstructible from the source folders.

**Not to oversell in the paper**: the fix removes the grossest artifacts (no more
single-descriptor logo saturating at 100, FPR no longer 100%), but the AUC stays
**below 0.5**, and the overall TPR (59.3%) stays **below** the FPR (76.5%) —
PhishZoo remains below the diagonal. A full grid sweep on a stratified subsample
of 60 captures tops out at AUC 0.506: no setting rescues the detector.

## Upstream integrity

Verification of 2026-08-05 against `github.com/Fujiaoji/PhishingEval` (Git blob
SHA comparison, i.e. byte-for-byte) over the 121 files of the six detector
folders:

| detector | upstream files | identical | divergent |
|---|---|---|---|
| `reproduce_phishpedia` | 20 | 19 | 0 |
| `reproduce_phishintention` | 64 | 62 | 0 |
| `VisualPhishnet` | 7 | 5 | 1 *(cache)* |
| `EMD` | 5 | 4 | 0 |
| `Involution` | 19 | 17 | 1 *(cache)* |
| `PhishZoo` | 6 | 6 | 0 |

The missing files are only the **result CSVs** that upstream ships with its
repository (`result.csv`, `eval_result_2025-03-10.csv`…) and a `.DS_Store`: no
code.

The two divergences are **target-list caching**, with no effect on scoring:
- `VisualPhishnet/eval_visualphishnet.py` — reuses `targetlist_emb_model.npy` if
  present instead of re-encoding; adds `-recompute_targetlist`;
- `Involution/.../eval_involution.py` — `get_targetlist_feature()` returns early
  if `dataset/targetlist_<tag>_feature.npy` exists.

**The caches were verified non-stale**: 3064 entries for Phishpedia and Involution
= exactly the 3064 `expand277` logos kept by the original rule (3353 images minus
289 `loginpage*`/`homepage*`); 9530 entries for EMD and VisualPhishNet = exactly
the 9530 `merge277` files starting with `T`, the original selection rule.

**The other five wrappers reimplement nothing**: they import and call the
original functions — `phishpedia_classifier_logo`/`phishpedia_config`
(Phishpedia), `phishpedia_classifier_OCR`/`credential_classifier_mixed_al`
(PhishIntention), `compute_all_distances` (VisualPhishNet), `get_signature`/
`get_feature` (EMD) — and Involution invokes `crop_logo.py` then
`eval_involution.py` as subprocesses. Only PhishZoo reimplements the matching
loop, and that reimplementation is verified strictly identical to the original
`SIFT` class (below).

### Run-time optimizations do not change the results

Each optimization was validated by **recomputing** the cached input with the
original function and comparing numerically (2026-08-05):

| optimization | detector | test run | max deviation |
|---|---|---|---|
| target-list embedding cache | Phishpedia | 46 logos re-encoded by the original `phishpedia_config()` | **0.000e+00** |
| cache + `load_siamese_ocr` | PhishIntention | 46 logos re-encoded by `phishpedia_config_OCR()`, **and** 12 images encoded by both model loaders | **0.000e+00** on both |
| signature cache | EMD | order of the 9530 entries reproduced + 12 signatures recomputed | identical order, **0.000e+00** |
| feature cache | Involution | 3064 CSV entries + 10 features recomputed under Paddle | **0.000e+00** |
| embedding cache | VisualPhishNet | order of the 9530 entries + 8 images re-read + 8 embeddings re-predicted | identical order, **~1e-6** (see below) |
| matching reimplementation | PhishZoo | compared to the original `SIFT` class | **0.000e+00** |

Five caches out of six are **bit-identical**. Only VisualPhishNet shows a residual
deviation of ~1e-6 on the embeddings (~3e-9 relative), float64 noise from a
slightly different `skimage.resize` computation path between cache construction
and now — neither a float32 cast nor a cache error (the order of the 9530 entries
is exact). **No verdict is affected**: the sample closest to the 1.0 threshold is
3.0e-4 away, i.e. 300× the perturbation.

> **The `worker_*.py` files are not part of the benchmark.** The persistent
> workers (`worker_phishpedia.py`, `worker_phishintention.py`,
> `worker_involution.py`) were only invoked by the (now removed) adversarial
> pipeline. No `bench_full` result goes through them.

> **Caveat on Phishpedia's `raw_score`.** The `raw_score` column is not an
> upstream quantity: `bench_phishpedia.py` itself computes the top-1 similarity of
> the **first** detected box (`raw_top1_similarity`), then replaces it with the
> original classifier's `siamese_conf` when the verdict is phishing. The
> **verdict** does come from `phishpedia_classifier_logo`, but any ROC/AUC
> computed on `raw_score` is a construction of the benchmark layer, to be
> described as such.

### PhishZoo

The 6 files of the `code/PhishZoo` folder present upstream (`eval_phishzoo.py`,
`utils.py`, `domain_map.pkl`, `setup.sh`, `download_model.sh`,
`requirement.txt`) are **bit-identical** (Git blob SHA). The original algorithm
was not touched; the fixes live only in `bench_phishzoo_fast.py`, which does not
exist upstream. In original mode, that wrapper produces scores **strictly
identical** to the pipeline that calls the original `SIFT` class
(`bench_phishzoo.py`), verified on a sample. One assumed deviation remains,
documented in the script header: the *no-HTML* case compares against all brands
instead of falling back on the URL tokens (15 samples out of 696, all
`real_phish`).

> **EMD is not the same problem.** Its denominator is constant (`s = 20`
> signature entries), there is nothing to fix: on `bench_full` the benign and
> phishing distributions overlap (medians 0.935 vs 0.936, 99% overlap, AUC 0.53).
> The piecewise transform of `get_feature` (`eval_emd.py:96-102`) compresses
> everything into [0.89, 0.98] but stays monotonic below 0.3, so it does not
> change the ranking. The behavior is a limitation of the method, not a bug.

## Important notes for AI-generated sites

- **Domain**: these models compare the logo's brand to the URL's domain to avoid
  false positives (the real PayPal site is not phishing). Since AI-generated
  captures have no real domain, a dummy domain is used
  (`make_input_csv.py -domain=...`): any brand match therefore becomes a phishing
  verdict, which is the intended behavior.
- **HTML**: PhishIntention (CRP heuristic) and PhishZoo (text pre-filter) use the
  HTML when it exists (`<name>.html` next to `<name>.png`). Without HTML:
  PhishIntention falls back on its visual CRP classifier; PhishZoo compares the
  capture against **all** brands (much slower).
- **Target lists**: `expand277` (logos) and `merge277` (captures) must be present
  in `data/targetlist/` (see `download_data.sh`).
