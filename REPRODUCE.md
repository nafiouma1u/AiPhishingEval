# Reproducing the paper

Three levels, from cheapest to most expensive. Each level only needs the
previous one's setup.

## Level 1: recompute every table from the released outputs (no model, ~1 min)

```bash
pip install -r envs/requirements-base.txt
python analysis/paper_tables.py
```

The script recomputes each table from the released per-page verdicts and
records, compares every cell with the value printed in the paper, writes one
CSV per table and `report.md` to `analysis/paper_tables/`, and exits non-zero on
any mismatch. Expected output: `63/63 checks match the manuscript`.

| Paper | What | Inputs | Notes |
|---|---|---|---|
| Table III | Flags, strict detections, benign flags | `data/runs/run04_realistic_domain/results/*.csv`, `data/bench_full/labels.csv` | Generated VLM rows use domain B; reference-based rows are domain-invariant (proof in `run04_realistic_domain/invariance_proof/`) |
| Table IV | Shared-brand differences, 95% intervals | `data/verdicts_consolidated.csv` | 23 brands, 2,000 paired brand-bootstrap draws, `numpy.random.default_rng(20260930)`, linear quantiles |
| Table V | Logo intervention (114 misses) | `code/reproduce_phishpedia/logo_swap_rq1.csv` | Brand-grouped interval: 55-80% with NumPy; the paper's 55-79% comes from `analysis/reanalyze.py` (Python `random`, same seed) |
| Table VI | Canonical minus original flag rate | `data/runs/run03_canonical_render/results/`, `data/bench_full/results/`, `data/runs/run01_local_domain_historical/` | Both renders at domain S |
| Table VII | Domain S vs. B on fixed screenshots | `data/runs/run01_local_domain_historical/`, `data/runs/run04_realistic_domain/` | |
| Table VIII | Local time, parameters, storage | `data/timing_historical/`, `data/bench_full/results/phishzoo.csv`, `benchmark/model_costs.json` | GMACs: `benchmark/cost_eval.py` |
| Table IX | API time, tokens, charges | `data/runs/run01_local_domain_historical/results/vlm_*.csv`, `benchmark/model_costs.json` | Prices recorded 2026-08-05; tokens from a 12-page sample |
| Table X | Strict losses after transformation | `attack/attack_runs_matrix/*/resistance_matrix.csv` and captures | Render screen (byte-identical or SSIM >= 0.999) needs `scikit-image` |
| Suppl. Table (no_score) | Missing native scores | `data/verdicts_consolidated.csv` | |
| Suppl. Appendix B | Prompts | `attack/prompts.py`, `provenance/prompts/`, `attack/appendix_prompts.pdf` | |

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
   pip install -r envs/requirements-base.txt     # base env: VLMs, renderer, analysis
   ollama pull qwen2.5vl:7b                       # local VLM (Ollama 0.32.5)
   cp attack/config.example.py attack/config.py   # OpenRouter key for API VLMs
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
6. Logo intervention (from `code/reproduce_phishpedia/`):
   `conda run -n env_phishpedia python logo_swap_rq1.py`.

Without the APWG captures (see `ACCESS_NOTE.md`) and the benign captures, the
real-world and benign rows cannot be re-executed; their released verdicts
remain usable for Level 1.

Expected variation: reference-based detectors are deterministic on fixed
inputs. API models are queried at temperature 0, but provider identifiers are
not immutable snapshots, so VLM verdicts can drift. Times depend on hardware
(paper: CPU only, 14 cores, 96 GB).

## Level 3: regenerate the clones and the transformation campaign (API cost)

```bash
# 50 brands per generator, reference screenshot = largest merge277 capture
python benchmark/exp1_build.py -n=50 -generator=claude -out=data/multigen/claude
#   (repeat for gpt, gemini, grok; then)
python benchmark/build_bench_full.py -out=data/bench_full

# RQ3: one site at a time from attack/seedset_detected5
python attack/run_attack_matrix.py -site=PayPal -generator=claude -fidelity_min=0.5
python attack/eval_resistance.py -run=attack/attack_runs_matrix/PayPal
```

Generation uses temperature 0.3 and a 16,000-token limit (32,000 for Gemini).
LLM outputs are not deterministic: regenerated pages will differ from the
released ones, which is why the released pages are the reference for Levels 1-2.
