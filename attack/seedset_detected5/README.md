# seedset_detected5 — attack seed set

5 AI-generated phishing clones out of the **24** that all 7 best detectors flag correctly.

Chosen so that **the target was unambiguously detected before the attack**: the 7 detectors agree on the verdict *and* on the brand, so any post-perturbation drop is caused by the attack.

| brand | sector | generator | Phishpedia margin | Involution margin |
|---|---|---|---|---|
| PayPal | payments | claude | +0.0778 | +0.1258 |
| ASB Bank Limited | banking (Oceania) | gemini | +0.086 | +0.0494 |
| Alaska USA Federal Credit Union | credit union (US) | gpt | +0.0171 | +0.1784 |
| Vodafone | telecom | grok | +0.0907 | +0.1568 |
| Netflix | streaming | grok | +0.0157 | +0.1261 |

## Per sample

- `site.png` — the AI clone, **starting point of the attack**
- `site.html` — its HTML, what the attacker perturbs
- `reference.png` — screenshot of the **real** site, fidelity anchor

## Files

- `manifest.json` — full metadata + per-detector baseline (verdict, predicted brand, raw score, margin above threshold)
- `input.csv` / `labels.csv` — same schema as the rest of the benchmark, so the set can be re-scored as-is

## Re-score the set (sanity check)

```bash
cd ../../benchmark
python run_all.py -input_csv=../attack/seedset_detected5/input.csv \
                  -input_folder=../attack/seedset_detected5 \
                  -results_dir=../attack/seedset_detected5/results
```

## Attack one target

```bash
cd ..
python attack_loop.py \
  -original_screenshot=seedset_detected5/PayPal/reference.png \
  -brand=PayPal -domain=ai-generated-site.local
```

Rebuild: `python attack/build_seedset.py`
