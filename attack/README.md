# Attack pipeline — robustesse des détecteurs face aux sites générés par IA

Campagne d'attaques adverses (RQ3) : chaque technique de la taxonomie raffinée
est appliquée au clone d'**un** site, en décrivant l'attaque au LLM.

- **Modèle de menace** : *blind single-shot*. Le LLM reçoit la **description** de
  l'attaque, les signaux qu'elle cible, le HTML du clone et sa capture, puis
  applique **cette** technique en gardant la page fidèle à la marque.
- Chaque attaque part du clone **original**, indépendamment des autres.
- Pour un site → **N versions attaquées** (une par technique) + un **contrôle**
  (le clone re-rendu sans modification, pour mesurer le bruit du re-rendu).
- **Porte de fidélité** : une version n'est retenue que si le juge de fidélité à
  la marque (`judge_fidelity`) la considère toujours reconnaissable comme la marque.

## Composants

| Fichier | Rôle |
|---|---|
| `render.py` | Rendu `.html → screenshot.png` (Selenium + Chrome headless) |
| `perceptual.py` | Mesures perceptuelles (SSIM/MAE vs capture originale) |
| `generators.py` | Générateurs LLM : Claude, GPT, Ollama + `mock` (sans API) ; `judge_fidelity` |
| `prompts.py` | Gabarit de reproduction (clone fidèle) + `SYSTEM` |
| `detector_bank.py` | Score une version (réutilise `benchmark/run_all.py`) |
| `run_attack_matrix.py` | Applique chaque technique de la taxonomie à un site, écrit les versions scorables |
| `adversarial_manipulation_visual.json` | Taxonomie des techniques (filtrées sur la similarité visuelle) |
| `seedset_detected5/` | Jeu de départ : clones détectés par les meilleurs détecteurs |

## Prérequis

- Interpréteur **conda base** (`python` of the base env) : contient
  `selenium`, `numpy`, `pillow`, `scikit-image`, `requests`. C'est lui qui lance
  la campagne (les détecteurs restent lancés dans leurs propres envs conda via
  `run_all.py`).
- **Chrome** installé (chromedriver téléchargé automatiquement par Selenium Manager).
- La **marque testée doit être dans la targetlist** (sinon les détecteurs ne
  peuvent pas la reconnaître — cf. la « voie B » d'ajout de marque).
- Clés API pour les générateurs réels : `ANTHROPIC_API_KEY`, `OPENAI_API_KEY` ;
  Ollama sur `http://localhost:11434`. SDK installés à la demande :
  `pip install anthropic openai` (import paresseux, non requis pour `mock`).

## Utilisation

```bash
BASE=python   # base environment (envs/requirements-base.txt)

$BASE attack/run_attack_matrix.py -site=PayPal -generator=claude
```

### Options

- `-site` : dossier dans `seedset_detected5/` (ex. `PayPal`).
- `-generator` : `claude,gpt,ollama,mock`.
- `-out` : répertoire de sortie (défaut `attack/attack_runs_matrix`).
- `-fidelity_min` : seuil de la porte de fidélité (version rejetée en dessous).
- `-skip_existing` : `yes` pour ne pas régénérer les versions déjà produites.
- `-taxonomy` : override du fichier de techniques (tests).

Les attaques non applicables par réécriture HTML (domaine, gradient/pixel sur le
rendu, timing JS) sont marquées et écartées par le script.

## Sorties : `attack_runs_matrix/<site>/`

```
_control/site.png (+ .html)   # clone re-rendu, aucune attaque (bruit du re-rendu)
<Txxx>/site.png (+ .html)     # clone après l'attaque Txxx
input.csv                     # brand, scr_path, domain (contrôle + attaques)
manifest.json                 # par version : attaque, fidélité, appliquée ?
```

Chaque version est écrite au format scorable par `benchmark/run_all.py` et
`benchmark/bench_vlm.py`.

## Notes

- Le générateur `mock` applique une édition triviale (filtre CSS) : il valide la
  mécanique mais **n'évade pas** — seuls les vrais LLM font des éditions utiles.
- La porte de fidélité est objectivée par `judge_fidelity` (juge de marque),
  pas par un seuil perceptuel fixe.
