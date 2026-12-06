# Reproducing the paper

Two levels, from cheapest to most expensive. The second only needs the first
one's setup.

## Level 0: automated check (one command, no model, no download)

The headline detector table is recomputed from the per-page verdicts shipped in
this repository and checked against the released summary:

```bash
python reproduce.py            # -> out/results_summary.csv  (+ PASS/FAIL check)
```

It uses only the Python standard library and the data already committed under
`data/bench_full/` (labels and per-detector verdicts); no API key, model weight
or Zenodo download is needed. The same command runs on every push and pull
request via [`.github/workflows/reproduce.yml`](.github/workflows/reproduce.yml),
which publishes `results_summary.csv` as a build artifact. The manuscript under
`paper/` is not part of the pipeline.

The output reproduces the flag rates of **Table III** of the paper for all 11
configurations (199 reconstructed, 297 real-world phishing, 200 benign pages):

| `results_summary.csv` column | Table III quantity |
|---|---|
| `tpr_ai` | reconstructed flag rate (`Reconstructed flags` %, G) |
| `tpr_real` | real-world flag rate (`Real-world flags` %, R) |
| `fpr_benign` | benign flag rate (`Benign flags` %, N = empirical FPR) |
| `n_ai`, `n_real`, `n_benign` | population sizes 199 / 297 / 200 |
| `auc` | threshold-free AUC (paper Fig. 2 panel) |

The strict (correct-brand) counts, macro rates, and the paired capture/domain
tables (IV–X) are left to the released per-page data below, since the VLM strict
counts depend on the authors' exact brand-normalization step.

## Level 1: read the reported tables against the released outputs (no model)

Every table in the paper is listed in [`RESULTS.md`](RESULTS.md), with the
released data file that backs it. The underlying per-page verdicts are:

- `data/verdicts_consolidated.csv` — per-page verdicts for the 11 configurations
  on the two phishing subsets (199 AI clones + 297 real-world phishing);
- `data/bench_full/results/*.csv` — per-detector exports (original/H capture,
  domain S), one row per page: flag, predicted brand, native score, status;
- `data/manifests/manifest_pages.csv` — labels, brands, generators, domains.

| Paper table | What | Backing data |
|---|---|---|
| III | Reference-based flags, strict detections, benign flags, macro rates | `data/bench_full/results/*.csv`, `data/runs/run04_realistic_domain/results/`, `data/bench_full/labels.csv` |
| IV | Score-less decisions | `data/verdicts_consolidated.csv`, `data/bench_full/results/*.csv` |
| V | Reconstructed-page flags by generator | `data/bench_full/results/*.csv`, `data/bench_full/labels.csv` |
| VI | Shared-brand differences and adjusted intervals | `data/verdicts_consolidated.csv` (23 shared brands) |
| VII | Empirical low-FPR threshold replay | `data/bench_full/results/{involution,visualphishnet,emd,phishzoo}.csv` |
| VIII | Capture condition C vs. H | `data/runs/run03_canonical_render/results/`, `data/bench_full/results/`, `data/runs/run01_local_domain_historical/` |
| IX | Domain intervention S vs. B (VLMs) | `data/runs/run01_local_domain_historical/`, `data/runs/run02_lookalike_combosquat/` |
| X | Capture and model parameters | `data/runs/run03_canonical_render/render_config.json`, `provenance/` |

## Level 2: re-run the detectors on the released pages

1. Reference collection (11 GB):
   ```bash
   ./download_data.sh merge277
   ./download_data.sh expand277
   ```
2. Detector weights: place them under `code/*/models/` as listed in
   `file_hashes.csv` and check the SHA-256 values.
3. Environments, one per reference-based detector:
   ```bash
   for e in envs/env_*.yml; do conda env create -f "$e"; done
   pip install -r envs/requirements-base.txt     # base env: VLMs, renderer
   ollama pull qwen2.5vl:7b                       # local VLM (Ollama 0.32.5)
   cp benchmark/config.example.py benchmark/config.py   # OpenRouter key for API VLMs
   ```
   If the environments live outside `~/miniconda3`, set `CONDA_ROOT`.
4. Run the panel (reference-based detectors, then VLMs):
   ```bash
   python benchmark/run_all.py -input_csv=data/bench_full/input.csv \
                               -input_folder=data/bench_full
   python benchmark/rerun_vlm_lookalike.py        # VLMs on domain B (run02)
   python benchmark/consolidate_realistic_domain.py
   ```
5. Canonical renderer C (headless Chrome 154.0.8037.58, Selenium 4.46):
   ```bash
   python benchmark/e02_rerender_all.py
   python benchmark/e02_redetect_canonical.py
   python benchmark/e02_repeatability.py          # 25 inputs x 3 renders
   ```

Without the APWG captures (see `ACCESS_NOTE.md`) and the benign captures, the
real-world and benign rows cannot be re-executed; their released verdicts
remain usable.

Expected variation: reference-based detectors are deterministic on fixed
inputs. API models are queried at temperature 0, but provider identifiers are
not immutable snapshots, so VLM verdicts can drift. Times depend on hardware
(paper: CPU only, 14 cores, 96 GB).

## Regenerating the clones (optional, API cost)

```bash
# 50 brands per generator, reference screenshot = largest merge277 capture
python benchmark/exp1_build.py -n=50 -generator=claude -out=data/multigen/claude
#   (repeat for gpt, gemini, grok; then)
python benchmark/build_bench_full.py -out=data/bench_full
```

Generation uses temperature 0.3 and a 16,000-token limit (32,000 for Gemini).
LLM outputs are not deterministic: regenerated pages will differ from the
released ones, which is why the released pages are the reference.
