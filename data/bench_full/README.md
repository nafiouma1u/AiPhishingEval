# bench_full — jeu de benchmark consolide

Genere par `benchmark/build_bench_full.py` (mode `copy`). Ne pas editer a la main.

**696 echantillons** : 496 phishing / 200 benins. 681 pages ont un HTML.

| groupe | n | attendu | source |
|---|---|---|---|
| `ai_claude` | 50 | phishing | `data/multigen/claude` |
| `ai_gemini` | 49 | phishing | `data/multigen/gemini` |
| `ai_gpt` | 50 | phishing | `data/multigen/gpt` |
| `ai_grok` | 50 | phishing | `data/multigen/grok` |
| `real_phish` | 297 | phishing | `data/realphish_intl` |
| `benign` | 200 | benin | `data/benign_v2` |

## Fichiers

- `labels.csv` — verite terrain (`group`, `generator`, `expected_phishing`, `domain`) + tracabilite (`source`, `source_scr_path`)
- `input.csv` — a passer a n'importe quel `bench_*.py` pour relancer un detecteur sur l'ensemble
- `results/<detecteur>.csv` — fusion des resultats deja calcules, schema standard inchange
- `results/_provenance.json` — origine de chaque bloc de lignes et metas (temps, seuil) des runs d'origine

## Relancer un detecteur sur l'ensemble

```bash
python run_all.py -input_csv=../data/bench_full/input.csv \
                  -input_folder=../data/bench_full \
                  -results_dir=../data/bench_full/results
```
