# Benchmark — robustesse des modèles face aux sites de phishing générés par IA

Ce dossier transforme PhishingEval en un banc d'essai unifié : chaque technique
de détection visuelle reçoit les **captures d'écran** de sites de phishing
générés par IA et produit, dans un format commun :

1. un **verdict phishing** (0/1) avec une **confiance calibrée** en % ;
2. si phishing : la **marque visée** avec une **confiance d'identification** ;
3. le **temps de traitement** (setup, inférence, temps par capture).

## Techniques couvertes

| Technique | Env conda | Entrée | Score natif |
|---|---|---|---|
| Phishpedia | `env_phishpedia` | capture | similarité cosinus du logo (Siamese) |
| PhishIntention | `env_phishintention` | capture (+ html si dispo) | similarité cosinus du logo (Siamese+OCR) |
| VisualPhishNet | `env_visualphishnet` | capture | distance L2 de la capture entière |
| EMD | `env_emd` | capture | similarité EMD (couleurs/positions) |
| PhishZoo | `env_phishzoo` | capture (+ html si dispo) | ratio de points SIFT appariés |
| Involution | `env_involution` | capture | similarité cosinus du logo croppé (RedNet) |
| DynaPhish | — | — | **non exécutable** (env non réinstallable, cf. README racine) |

Cinq **VLM** sont évalués en plus des 6 techniques historiques, avec le même
schéma de sortie (`bench_vlm.py`) : quatre modèles distants via OpenRouter
(Claude Sonnet 4.5, GPT-4o, Gemini 2.5 Pro, Grok 4.5) et **un modèle local**,
`qwen2.5vl:7b` servi par Ollama.

```bash
# VLM distant (defaut)
python bench_vlm.py -input_csv=... -input_folder=... -output_csv=... -model=openai/gpt-4o
# VLM local : API compatible OpenAI d'Ollama, aucun cout, aucune donnee ne sort
python bench_vlm.py -input_csv=... -input_folder=... -output_csv=results/vlm_qwen.csv \
                    -provider=ollama
```

Le provider `ollama` réutilise **exactement** le même prompt, le même parsing et
le même comptage de tokens que les modèles distants : la comparaison est donc
directe. `vlm_qwen` est en `DIRECT_RUN` dans `build_bench_full.py` — scoré
directement sur `bench_full`, jamais refusionné depuis les dossiers sources qui
ne le contiennent pas.

## Jeu consolidé : `data/bench_full/`

Tout le benchmark tient dans **un seul dossier**, construit par
`build_bench_full.py` à partir des 6 jeux montés séparément. Aucun détecteur
n'est relancé : les résultats déjà calculés sont fusionnés et les `scr_path`
réécrits.

| groupe | n | attendu | source d'origine |
|---|---|---|---|
| `ai_claude` | 50 | phishing | `data/multigen/claude` |
| `ai_gemini` | 49 | phishing | `data/multigen/gemini` |
| `ai_gpt` | 50 | phishing | `data/multigen/gpt` |
| `ai_grok` | 50 | phishing | `data/multigen/grok` |
| `real_phish` | 297 | phishing | `data/realphish_intl` (APWG) |
| `benign` | 200 | bénin | `data/benign_v2` (web.archive) |
| **total** | **696** | 496 phishing / 200 bénins | |

```bash
python build_bench_full.py                # copie les images (~300 Mo)
python build_bench_full.py -mode=symlink  # liens symboliques, 0 octet dupliqué

# évaluations, toutes sur le même dossier :
python eval_matrix.py -labels=../data/bench_full/labels.csv \
                      -results=../data/bench_full/results -out_dir=../data/bench_full
python fpr_eval.py    -labels=../data/bench_full/labels.csv \
                      -results_dir=../data/bench_full/results -out_dir=../data/bench_full

# relancer un détecteur sur l'ensemble :
python run_all.py -input_csv=../data/bench_full/input.csv \
                  -input_folder=../data/bench_full \
                  -results_dir=../data/bench_full/results
```

### Tableau de synthèse final + figure

```bash
python final_summary.py                  # -> data/bench_full/
python final_summary.py -out_dir=../slides
```

Produit `final_summary.csv`, `final_summary.md` (à coller dans le papier) et
`fig_final.pdf` / `.png`. Tout est **recalculé depuis `bench_full`**, rien n'est
codé en dur : à relancer après tout changement de seuil ou de résultats.

La figure a deux panneaux partageant le même ordre de lignes (AUC décroissante) :
barres horizontales pour les trois taux, puis l'AUC en points avec la ligne de
hasard à 0.50, qui rend visible d'un coup d'œil les détecteurs *sous* la
diagonale. Palette en niveaux de gris + hachure (charte `paper_figures.py`) :
c'est le cas impression N&B / daltonisme total où la texture est l'encodage
secondaire légitime, et la hachure est réservée au FPR — la seule série dont une
valeur haute est mauvaise.

### Coût de traitement

```bash
python cost_eval.py                      # -> cost_summary.csv + fig_cost.pdf/.png
python cost_eval.py -cpu_usd_hour=0.34   # option : chiffrer aussi le temps CPU
```

Croise les temps par site mesurés dans les CSV de résultats, les faits modèles
de `model_costs.json` (paramètres, MACs, poids sur disque) et le prix API des
VLM. Produit temps d'inférence, débit, paramètres, GFLOPs/site, tokens
entrée/sortie, taille des poids, cache targetlist, $/1000 sites et
**$/détection**. Sorties en anglais (`cost_summary.csv`, `fig_cost.pdf/.png`).

**Modèle de coût.** Chaque détecteur est décrit par le temps d'inférence par
site (mesuré pour tous), puis par les grandeurs propres à sa nature :

| | temps | params (M) | GFLOPs/site | tokens in/out | $ |
|---|---|---|---|---|---|
| détecteurs locaux | mesuré | mesuré | mesuré | — | **0** |
| VLM (API) | mesuré | non publié | non publié | mesurés | tokens × prix |

Les détecteurs locaux ne sont facturés par personne : leur coût monétaire est
**0 par définition**. Le coût VLM vient des tokens d'**entrée** et de **sortie**
mesurés × le prix OpenRouter — les deux postes comptent, c'est ce qui sépare
Gemini (432 tokens de sortie par site, du raisonnement) de GPT-4o (31).
Réessais d'API inclus puisqu'ils sont facturés.

`-cpu_usd_hour` (0 par défaut) permet d'ajouter en option un coût d'opportunité
du temps CPU, si l'on veut chiffrer l'infrastructure plutôt que la facture.

Le temps agrégé est le temps mur **total réellement mesuré**, jamais la médiane
× n : les distributions sont très asymétriques (PhishZoo, médiane 5,2 s mais
moyenne 10,9 s). La médiane ne sert qu'à décrire la latence typique.

**Unités.** Les sorties sont en **GFLOPs = 2 × MACs**. Le fichier
`model_costs.json` stocke des MACs (unité non ambiguë, celle des compteurs), la
conversion se fait à l'affichage.

`model_costs.json` contient des valeurs **mesurées**, pas estimées : `fvcore`
pour torch/detectron2, `paddle.flops` pour Paddle, le profileur TF pour Keras.
Attention, les trois n'ont pas la même convention — le profileur TF renvoie des
FLOPs (= 2 × MACs), sa valeur y est donc déjà divisée par deux. **Tout le
fichier est en MACs**, l'unité des papiers. Ne pas éditer une valeur sans
refaire la mesure.

Les tokens des VLM sont mesurés par l'accumulateur d'usage ajouté à
`bench_vlm.py`, qui écrit un `<sortie>_usage.json` à chaque run. Les prix
viennent de l'API OpenRouter (relevés, pas cités de mémoire) — à re-relever
avant publication, ils bougent.

Deux résultats structurants :

- **Le détecteur de logos coûte tout.** Phishpedia, PhishIntention et
  Involution partagent le même Faster-RCNN, qui représente ~566-568 des
  ~572-592 GFLOPs par site, soit **96 % du calcul**. L'appariement de marque
  (Siamese, RedNet) est comparativement gratuit. VisualPhishNet, qui n'a pas de
  détecteur d'objets et encode la capture entière en un passage, coûte **19 ×
  moins** (30.8 GFLOPs) — mais son AUC n'est que de 0.622.
- **EMD corrigé est peu coûteux en calcul et plus rapide.** Son profil compte
  environ 0,15 GMAC (0,30 GFLOP) par site. Après correction des signatures
  courtes et vectorisation des comparaisons, une relance sérielle sur les 696
  pages prend 0,45 s/site en moyenne. L'ancienne mesure de 8,48 s/site
  caractérise la copie non vectorisée ; voir `audit/required_fixes_report.md`.

`labels.csv` garde la traçabilité vers le jeu d'origine (`source`,
`source_scr_path`) et `results/_provenance.json` conserve les métadonnées
(temps, seuils) de chaque run source. Les 50 pages légitimes de référence
présentes dans chaque dossier `multigen/<gen>/real/` ne sont pas reprises :
identiques d'un générateur à l'autre, elles font doublon avec le jeu bénin v2.

## Confiances calibrées

Chaque technique a son propre score natif (similarité 0–1, ratio 0–100,
distance…) et son propre seuil de décision. Pour les comparer, la
`phishing_confidence` est une **sigmoïde centrée sur le seuil de décision** de
la technique : score au seuil → 50 %, nettement au-dessus → proche de 100 %.
Le score natif brut (`raw_score`) est toujours conservé dans les CSV pour vos
analyses. La `brand_confidence` est la similarité native normalisée [0..1] du
logo/de la capture apparié(e) à la marque prédite.

## Utilisation

```bash
# 1. Déposer les captures (png) des sites générés par IA, par ex. :
#    data/ai_generated/PayPal/site1.png  (un dossier par marque visée)
#    Si le HTML généré est disponible, le mettre à côté : site1.html

# 2. Construire le CSV d'entrée
cd PhishingEval/benchmark
python make_input_csv.py -input_folder=../data/ai_generated -brand_from_folder

# 3. Lancer les 6 techniques + le récapitulatif
python run_all.py -input_csv=../data/ai_generated/input.csv \
                  -input_folder=../data/ai_generated

# (option) un sous-ensemble :
python run_all.py -input_csv=... -input_folder=... -techniques=phishpedia,emd

# (option) régénérer seulement le récapitulatif
python summarize.py
```

Test rapide sur les 3 échantillons du dépôt :

```bash
python run_all.py -input_csv=../data/data_test/data_test.csv \
                  -input_folder=../data/data_test
```

## Sorties (`benchmark/results/`)

- `<technique>.csv` — une ligne par capture :
  `scr_path, true_brand, is_phishing, phishing_confidence, raw_score,
  pred_brand, brand_confidence, time_seconds, note`
  (`pred_brand` n'est renseignée que si `is_phishing=1` ; la note contient le
  meilleur match même quand le verdict est bénin)
- `<technique>_meta.json` — temps de setup/inférence, seuil, type de score
- `timings.json` — temps murs mesurés par l'orchestrateur
- `summary.csv` / `summary.md` — tableau comparatif final
- `logs/<technique>.log` — sortie complète de chaque script

## Seuils par défaut (modifiables via `-threshold` de chaque `bench_*.py`)

| Technique | Seuil | Sens |
|---|---|---|
| Phishpedia / PhishIntention | 0.83 | similarité ≥ seuil ⇒ phishing |
| Involution | **0.70** | similarité ≥ seuil ⇒ phishing |
| EMD | **0.94** | similarité ≥ seuil ⇒ phishing |
| PhishZoo | 40 | ratio SIFT > seuil ⇒ phishing |
| VisualPhishNet | 1.0 | distance ≤ seuil ⇒ phishing |

Ces valeurs sont celles de l'upstream — voir la section suivante pour leur
provenance exacte, et pourquoi Involution et EMD ont dû être corrigés.

### Où les seuils d'origine sont réellement définis (corrigé le 2026-08-05)

Deux détecteurs — EMD et Involution — ont un `eval_*.py` qui **n'émet aucun
verdict** : il écrit seulement un score de similarité (`pred_score`,
`pred_value`). Le seuil de décision est alors défini **uniquement dans les
notebooks `code/analyze/`**, et le benchmark utilisait des valeurs fausses :

| détecteur | seuil d'origine | source | valeur utilisée avant | corrigé |
|---|---|---|---|---|
| Phishpedia | 0.83 | `phishintention_eval(siamese_ts=0.83)` | 0.83 | — |
| PhishIntention | 0.83 | `eval_phishintention.py:515` | 0.83 | — |
| VisualPhishNet | 1 | `eval_visualphishnet.py:175` (`ts = 1`) | 1.0 | — |
| PhishZoo | 40 | `eval_phishzoo.py:264` + notebook | 40 | — |
| **EMD** | **0.94** | `analyze_emd.ipynb` (`pred_score >= 0.94`) | **0.6** | ✅ |
| **Involution** | **0.7** | `analyze_involution.ipynb` (`pred_value >= 0.7`) | **0.83** | ✅ |

Le `emd_ = 0.6` de `eval_emd.py:141` est **du code mort** : le test
`if emd > emd_:` y est commenté (ligne 200), et le commentaire `#[0.94]` sur la
même ligne pointe la vraie valeur. Le 0.83 d'Involution était en fait le seuil
de Phishpedia, repris par erreur.

Effet de la correction sur `bench_full` :

| | avant | après (seuil d'origine) |
|---|---|---|
| EMD | TPR 91.7 % / FPR **97.0 %** | TPR 32.3 % / FPR **30.0 %** |
| Involution | TPR **34.7 %** / FPR 9.5 % | TPR **62.7 %** / FPR 10.5 % |

Le « EMD flagge tout » était donc un artefact de notre seuil, pas une propriété
de la méthode ; et Involution était **nettement sous-évalué**. Les AUC, elles,
sont inchangées (indépendantes du seuil) : EMD 0.529, Involution 0.806.

Les verdicts ont été régénérés par `rethreshold.py`, qui recalcule les colonnes
de décision à partir de `raw_score` sans relancer le détecteur. La méthode a été
**validée contre un vrai re-run** d'Involution à 0.7 : `is_phishing`,
`raw_score` et `pred_brand` identiques sur les 696 lignes.

> **Origine des seuils (à préciser en publication).** Ces seuils de décision sont
> fixés dans la couche benchmark (`bench_*.py`) et passés en argument aux fonctions
> de classification **d'origine** de PhishingEval (ex. `phishpedia_classifier_logo(ts=...)`),
> dont le code est byte-identique à l'upstream (vérifié). L'**algorithme** de
> détection est donc authentique ; le **point de fonctionnement** est un paramètre
> du benchmark, conforme aux valeurs du papier PhishingEval. Pour une évaluation
> indépendante du seuil, utiliser la ROC-AUC (voir `exp1_eval.py`).

### PhishZoo : normalisation corrigée

Le score PhishZoo publié est `matchNum * 100 / nb_descripteurs_du_logo`
(`eval_phishzoo.py:204`), avec un test de Lowe à **0.9**. Deux conséquences
mesurées sur les 200 pages bénignes : des logos de la targetlist n'ayant qu'**un
seul** descripteur SIFT (`Luno||7.png`) atteignent mécaniquement un ratio de 100,
et à un ratio de Lowe de 0.9 le test n'écarte quasiment aucun appariement
aléatoire (un logo Apple obtient 89 appariements sur 112 contre une capture
Amazon sans rapport). Résultat publié : **FPR de 100 %** et **AUC de 0.31**,
c'est-à-dire un score *anti-corrélé* avec la vérité terrain.

`bench_phishzoo_fast.py` expose trois garde-fous, actifs par défaut :
`-min_logo_kp=20` (écarte les logos dont le dénominateur est trop petit — 2.7 %
des logos, aucune marque perdue), `-min_match_kp=4` (minimum absolu
d'appariements) et `-lowe_ratio=0.8` (recommandation de Lowe).
`-min_logo_kp=0 -min_match_kp=0 -lowe_ratio=0.9` reproduit exactement le
comportement publié, à utiliser pour la ligne « as published ».

Mesuré sur les 696 échantillons de `bench_full` :

| | AUC | TPR | FPR bénin |
|---|---|---|---|
| PhishZoo publié | 0.306 | 90.5 % | 100 % |
| PhishZoo corrigé | 0.412 | 59.3 % | 76.5 % |

**Seule la version corrigée est conservée** dans `bench_full/results/phishzoo.csv` ; la version publiée est archivée dans `bench_full/results/_archive/phishzoo_as_published.csv` et reste reconstructible depuis les dossiers sources.

**À ne pas sur-vendre dans le papier** : la correction supprime les artefacts les plus grossiers (plus de logo à un seul descripteur qui sature à 100, FPR qui n'est plus de 100 %), mais l'AUC reste **sous 0.5**, et le TPR global (59.3 %) reste **inférieur** au FPR (76.5 %) — PhishZoo demeure sous la diagonale. Un balayage complet de la grille sur un sous-échantillon stratifié de 60 captures plafonne à AUC 0.506 : aucun réglage ne sauve le détecteur.

## Intégrité vis-à-vis de l'upstream

Vérification du 2026-08-05 contre `github.com/Fujiaoji/PhishingEval` (comparaison
des SHA de blob Git, donc octet par octet) sur les 121 fichiers des 6 dossiers
de détecteurs :

| détecteur | fichiers upstream | identiques | divergents |
|---|---|---|---|
| `reproduce_phishpedia` | 20 | 19 | 0 |
| `reproduce_phishintention` | 64 | 62 | 0 |
| `VisualPhishnet` | 7 | 5 | 1 *(cache)* |
| `EMD` | 5 | 4 | 0 |
| `Involution` | 19 | 17 | 1 *(cache)* |
| `PhishZoo` | 6 | 6 | 0 |

Les fichiers manquants sont uniquement les **CSV de résultats** que l'upstream
livre avec son dépôt (`result.csv`, `eval_result_2025-03-10.csv`…) et un
`.DS_Store` : aucun code.

Les deux divergences sont des **mises en cache de la targetlist**, sans aucun
effet sur le scoring :
- `VisualPhishnet/eval_visualphishnet.py` — réutilise `targetlist_emb_model.npy`
  s'il existe au lieu de ré-encoder ; ajoute `-recompute_targetlist` ;
- `Involution/.../eval_involution.py` — `get_targetlist_feature()` sort tôt si
  `dataset/targetlist_<tag>_feature.npy` existe.

**Les caches ont été vérifiés non périmés** : 3064 entrées pour Phishpedia et
Involution = exactement les 3064 logos de `expand277` retenus par la règle
d'origine (3353 images moins 289 `loginpage*`/`homepage*`) ; 9530 entrées pour
EMD et VisualPhishNet = exactement les 9530 fichiers de `merge277` commençant
par `T`, la règle de sélection d'origine.

**Les 5 autres wrappers n'ont rien réimplémenté** : ils importent et appellent
les fonctions d'origine — `phishpedia_classifier_logo`/`phishpedia_config`
(Phishpedia), `phishpedia_classifier_OCR`/`credential_classifier_mixed_al`
(PhishIntention), `compute_all_distances` (VisualPhishNet), `get_signature`/
`get_feature` (EMD) — et Involution invoque `crop_logo.py` puis
`eval_involution.py` en sous-processus. Seul PhishZoo réimplémente la boucle de
matching, et cette réimplémentation est vérifiée strictement identique à la
classe `SIFT` d'origine (ci-dessous).

### Les optimisations de temps de run ne changent pas les résultats

Chaque optimisation a été validée en **recalculant** l'entrée mise en cache avec
la fonction d'origine et en comparant numériquement (2026-08-05) :

| optimisation | détecteur | test mené | écart max |
|---|---|---|---|
| cache embeddings targetlist | Phishpedia | 46 logos ré-encodés par `phishpedia_config()` d'origine | **0.000e+00** |
| cache + `load_siamese_ocr` | PhishIntention | 46 logos ré-encodés par `phishpedia_config_OCR()`, **et** 12 images encodées par les deux chargements de modèle | **0.000e+00** sur les deux |
| cache signatures | EMD | ordre des 9530 entrées reproduit + 12 signatures recalculées | ordre identique, **0.000e+00** |
| cache features | Involution | 3064 entrées du CSV + 10 features recalculées sous Paddle | **0.000e+00** |
| cache embeddings | VisualPhishNet | ordre des 9530 entrées + 8 images relues + 8 embeddings re-prédits | ordre identique, **~1e-6** (voir ci-dessous) |
| réimplémentation du matching | PhishZoo | comparé à la classe `SIFT` d'origine | **0.000e+00** |

Cinq caches sur six sont **identiques au bit près**. Seul VisualPhishNet montre
un écart résiduel de ~1e-6 sur les embeddings (~3e-9 en relatif), du bruit
float64 dû à un chemin de calcul légèrement différent dans `skimage.resize`
entre la construction du cache et aujourd'hui — ce n'est ni un cast float32 ni
une erreur de cache (l'ordre des 9530 entrées est exact). **Aucun verdict n'est
affecté** : l'échantillon le plus proche du seuil de 1.0 en est à 3.0e-4, soit
300 fois la perturbation.

> **Les `worker_*.py` ne concernent pas le benchmark.** Les workers persistants
> (`worker_phishpedia.py`, `worker_phishintention.py`, `worker_involution.py`)
> ne sont invoqués que par `attack/workers.py`, le pipeline adverse. Aucun
> résultat de `bench_full` ne passe par eux.

> **Réserve sur `raw_score` de Phishpedia.** La colonne `raw_score` n'est pas
> une grandeur de l'upstream : `bench_phishpedia.py` calcule lui-même la
> similarité top-1 de la **première** boîte détectée (`raw_top1_similarity`),
> puis la remplace par `siamese_conf` du classifieur d'origine quand le verdict
> est phishing. Le **verdict** vient bien de `phishpedia_classifier_logo`, mais
> toute ROC/AUC calculée sur `raw_score` est une construction de la couche
> benchmark, à décrire comme telle.

### PhishZoo

Les 6 fichiers du dossier `code/PhishZoo`
présents en amont (`eval_phishzoo.py`, `utils.py`, `domain_map.pkl`,
`setup.sh`, `download_model.sh`, `requirement.txt`) sont **identiques au bit
près** (SHA de blob Git). L'algorithme d'origine n'a pas été touché ; les
correctifs vivent uniquement dans `bench_phishzoo_fast.py`, qui n'existe pas en
amont. En mode original, ce wrapper produit des scores **strictement identiques**
au pipeline qui appelle la classe `SIFT` d'origine (`bench_phishzoo.py`),
vérifié sur échantillon. Un seul écart assumé subsiste, documenté dans l'en-tête
du script : le cas *sans HTML* compare à toutes les marques au lieu de retomber
sur les tokens de l'URL (15 échantillons sur 696, tous `real_phish`).

> **EMD ne relève pas du même problème.** Son dénominateur est constant
> (`s = 20` entrées de signature), il n'y a rien à corriger : sur `bench_full`
> les distributions bénin et phishing sont superposées (médianes 0.935 vs 0.936,
> 99 % de recouvrement, AUC 0.53). La transformation par morceaux de
> `get_feature` (`eval_emd.py:96-102`) comprime tout dans [0.89, 0.98] mais reste
> monotone sous 0.3, donc ne change pas le classement. Le trait est une limite
> de la méthode, pas un bug.

## Notes importantes pour les sites générés par IA

- **Domaine** : ces modèles comparent la marque du logo au domaine de l'URL
  pour éviter les faux positifs (le vrai site PayPal n'est pas du phishing).
  Les captures générées par IA n'ayant pas de vrai domaine, un domaine factice
  est utilisé (`make_input_csv.py -domain=...`) : tout match de marque devient
  donc un verdict phishing, ce qui est le comportement voulu.
- **HTML** : PhishIntention (heuristique CRP) et PhishZoo (pré-filtre textuel)
  exploitent le HTML s'il existe (`<nom>.html` à côté de `<nom>.png`).
  Sans HTML : PhishIntention se rabat sur son classifieur CRP visuel ;
  PhishZoo compare la capture à **toutes** les marques (beaucoup plus lent).
- **Targetlists** : `expand277` (logos) et `merge277` (captures) doivent être
  présentes dans `data/targetlist/` (cf. `download_data.sh`).

## Slides

`slides/update_slides.py` répercute les résultats courants de `bench_full` dans
`slides/AI_phishing_benchmark.pptx` : chiffres des tableaux, figures, et la
slide « Processing cost per detector ». Le deck est construit en zones de texte
positionnées à la main, donc le script réécrit le **texte des runs existants**
sans toucher à la mise en forme, et construit les nouvelles slides avec la même
charte (bandeau `#0B5C8A`, cellules `#F2F4F6`, vert `#1A7A4A` / rouge `#B03A2E`).

```bash
cd slides && python update_slides.py        # sauvegarde .bak au premier passage
```

**Le script n'est pas idempotent** pour l'ajout de slides : relancé deux fois il
ajouterait deux slides de coût. Repartir de `AI_phishing_benchmark.pptx.bak`
avant de le relancer.
