# Attack pipeline — robustesse des détecteurs face aux sites générés par IA

Boucle itérative qui évalue la robustesse des 6 détecteurs de phishing face à
des sites régénérés par IA. Grille **{générateur} × {bras} × {V1..Vn}** :

- **V0** = site original (capture + HTML fournis).
- **V1** = reproduction par l'IA (identique aux 3 bras d'un même générateur).
- à chaque tour : **rendu → score (6 détecteurs) → verdict → garde perceptuel →
  génération de Vi+1 à partir de Vi**.
- **3 bras** (niveau de feedback donné à l'IA) :
  - `blind` : aucun retour du détecteur ;
  - `score` : scores/marges des détecteurs encore flaggés ;
  - `guided` : scores **+ explications** (zones saillantes/couleurs/keypoints) des flaggés.
- **Objectif d'édition** : baisser la similarité (meilleur match, `top_norm`).
- **Arrêt anticipé** : dès qu'aucun détecteur ne flague (même si `i < n`).

## Composants

| Fichier | Rôle |
|---|---|
| `render.py` | Rendu `.html → screenshot.png` (Selenium + Chrome headless) |
| `perceptual.py` | Garde perceptuel : SSIM/MAE de Vi vs capture originale |
| `generators.py` | Générateurs LLM : Claude, GPT, Ollama + `mock` (sans API) |
| `prompts.py` | Gabarits de prompt (reproduction + 3 bras) |
| `detector_bank.py` | Score une version (réutilise `benchmark/run_all.py`) + explications (`explain_*.py`) |
| `attack_loop.py` | Orchestrateur : grille, boucle, arrêt anticipé, stockage, résumé |

## Prérequis

- Interpréteur **conda base** (`python` of the base env) : contient
  `selenium`, `numpy`, `pillow`, `scikit-image`, `requests`. C'est lui qui lance
  l'orchestrateur (les détecteurs restent lancés dans leurs propres envs conda
  via `run_all.py` / `explain_*.py`).
- **Chrome** installé (chromedriver téléchargé automatiquement par Selenium Manager).
- La **marque testée doit être dans la targetlist** (sinon les détecteurs ne
  peuvent pas la reconnaître — cf. la « voie B » d'ajout de marque).
- Clés API pour les générateurs réels : `ANTHROPIC_API_KEY`, `OPENAI_API_KEY` ;
  Ollama sur `http://localhost:11434`. SDK installés à la demande :
  `pip install anthropic openai` (import paresseux, non requis pour `mock`).

## Utilisation

```bash
BASE=python   # base environment (envs/requirements-base.txt)

# Test de la mécanique (sans API, détecteurs rapides) :
$BASE attack/attack_loop.py \
  -original_screenshot=data/data_test/ai_generated/Paypal/site1.png \
  -brand=Paypal -n=4 -generators=mock -arms=blind,guided \
  -techniques=visualphishnet,emd -min_ssim=0.5

# Expérience réelle (les 6 détecteurs, 3 bras, 3 générateurs) :
$BASE attack/attack_loop.py \
  -original_screenshot=<capture_du_vrai_site.png> \
  -original_html=<html_du_vrai_site.html> \
  -brand=<Marque> -domain=<marque.com> -n=8 \
  -generators=claude,gpt,ollama -arms=blind,score,guided \
  -techniques=phishpedia,phishintention,visualphishnet,emd,phishzoo,involution \
  -min_ssim=0.85
```

### Options

- `-n` : nombre max d'itérations/versions.
- `-generators` : `claude,gpt,ollama,mock` (séparés par des virgules).
- `-arms` : `blind,score,guided`.
- `-techniques` : sous-ensemble des 6 détecteurs (les 3 deep — phishpedia,
  phishintention, involution — sont **lents** car ils ré-encodent la targetlist ;
  `visualphishnet,emd,phishzoo` sont plus rapides pour itérer).
- `-min_fidelity` : budget de fidélité à la marque (Vi+1 rejeté en dessous ;
  SSIM+couleur vs capture originale, ou juge LLM si `-fidelity_method=llm`).

#### Anti-répétition (débloque le hill-climb)

- `-candidates` : nombre de variantes générées par itération ; on garde la
  meilleure (fitness la plus basse, fidélité en cas d'égalité). Défaut `1`.
- `-temp_step` : hausse de température appliquée à chaque **rejet consécutif**
  (sort la boucle de l'ornière quand le même prompt reproduit la même page).
  Défaut `0.15`.
- `-max_temp` : plafond de cette hausse. Défaut `0.9`.
- `-patience` : arrêt anticipé après `k` rejets consécutifs (`0` = désactivé →
  va jusqu'à `n`). `stop_reason=patience_exhausted`.

À chaque tour, le prompt rappelle aussi à l'IA ses tentatives précédentes (score
obtenu, accepté/rejeté) avec la consigne de tenter un changement
*substantiellement différent* — c'est le cœur de l'anti-répétition. `trajectory.json`
enregistre désormais `temperature` et `candidates` par version.

## Sorties : `attack_runs/<run_id>/`

```
config.json                 # paramètres du run
V0_original.png             # capture du vrai site (ancre perceptuelle)
run.log                     # journal détaillé (détecteurs)
<generator>/
  V1/  site.html  screenshot.png  scores.json  explain/  scores/
  blind/  V2/ V3/ ...  trajectory.json
  score/  V2/ ...      trajectory.json
  guided/ V2/ ...      trajectory.json
summary.csv                 # generator × arm : succès, I2E, stop_reason, ssim final
```

Chaque `Vi/` contient : `site.html`, `screenshot.png`, `scores.json`,
`prompt.txt` (prompt utilisé), et `scores/` (CSV bruts des détecteurs).
`trajectory.json` trace, par version : `n_flagged`, détecteurs flaggés, scores
normalisés et distance perceptuelle.

## Métriques (dans `summary.csv` / `trajectory.json`)

- **I2E** (*iterations-to-evade*) : plus petit `i` où plus aucun détecteur ne
  flague (`None` si non évadé en `n`).
- **success** : évasion atteinte en ≤ `n`.
- **final_flagged** : nb de détecteurs encore flaggés à l'arrêt.
- **final_ssim** : proximité perceptuelle à l'original à l'arrêt.

Comparaisons visées : **blind vs score vs guided** (apport de l'explication) et
**claude vs gpt vs ollama** (générateur le plus performant).

## Notes

- Le générateur `mock` applique une édition triviale (filtre CSS) : il valide la
  mécanique mais **n'évade pas** — seuls les vrais LLM font des éditions utiles.
- Le garde perceptuel enregistre le SSIM à chaque version ; il n'y a pas encore
  de rejet/rollback automatique si hors budget (à activer ensuite si besoin).
- Traduction saillance → édition : actuellement « boîte noire » (l'IA reçoit le
  screenshot + les zones saillantes + les scores et décide). Le mapping vers les
  éléments DOM est une amélioration future.
