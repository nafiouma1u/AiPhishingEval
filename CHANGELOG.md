# Journal des changements

Toute correction du protocole, des donnees ou du code d'evaluation est consignee
ici (E00 : separation nette de l'ancien et du nouveau, aucune reecriture
silencieuse). Dates en UTC.

Le registre fige des configurations est dans `provenance/config_registry.{json,md}` ;
les empreintes dans `provenance/file_hashes.csv` ; les prompts VLM verbatim dans
`provenance/prompts/`.

## Versionnage des corpus et des executions

- `data/bench_full/results/` = **execution historique de reference** (clones IA
  servis sur le domaine factice `ai-generated-site.local`). Ne pas ecraser.
- `data/runs/run01_local_domain_historical/` = copie figee de cette execution
  VLM historique.
- `data/runs/run02_lookalike_combosquat/` = **nouveau run** : clones IA re-servis
  sur un domaine sosie combosquatte `secure-<marque>-login.com`, VLM seuls. Ne
  remplace aucune capture ni aucun CSV historique.

## 2026-09-29 — Run v2 : domaine sosie (VLM seuls)

- **Motivation** : `ai-generated-site.local` (TLD reserve) est trivialement
  reconnaissable par un VLM et surestimait la porte de domaine. Remplace par un
  combosquat realiste, forme la plus courante des vrais kits.
- **Portee** : seuls les 199 clones IA re-scores (benin et phishing reel gardent
  leur vrai domaine). Panel VLM : Claude, Grok, GPT, Gemini (API), Qwen-7B (local).
- **Entrees** : `data/bench_full/input_ai_lookalike.csv`,
  `data/bench_full/lookalike_domains.csv` (mapping marque -> domaine sosie).
- **Sorties** : `data/runs/run02_lookalike_combosquat/results/`.
- **Resultat** (TPR sur les 199 clones IA, `.local` -> sosie) : Claude 98,0->100,0 ;
  Grok 98,5->99,5 ; GPT 99,5->98,0 ; Gemini 99,5->100,0 (tous dans le bruit) ;
  **Qwen-7B 82,4->66,8 (-15,6 pt, 36 clones basculent phishing->benin)**. Sous une
  porte de domaine realiste, seul le petit modele local s'effondre.
- **Reserve de portee** : le combosquat garde le nom de marque en clair dans le
  domaine, donc reste facile a raisonner pour un modele frontiere. Tester
  l'homoglyphe (`pаypal.com`) pour attaquer la perception du domaine lui-meme.

### Incident de manipulation, corrige

- Au cours de la mise en place, `data/bench_full/results/vlm_*.csv` avait ete
  **ecrase** par le run sosie. **Restaure** depuis la sauvegarde
  `_local_domain_baseline/` ; le run sosie a ete deplace dans son propre
  repertoire versionne. `results/` est de nouveau l'execution historique intacte.

## 2026-09-30 — Jeu canonique "domaine realiste" + rapport final

- **Jeu consolide** : `data/runs/run04_realistic_domain/`. Clones IA servis sur
  combosquat `secure-<marque>-login.com`. VLM = resultats du run sosie (run02) ;
  reference (6) = reportes de bench_full (.local). `benchmark/consolidate_realistic_domain.py`.
- **Invariance au faux domaine PROUVEE** : Phishpedia 0/199, PhishIntention 0/199,
  Involution 0/199 differences entre combosquat et .local (EMD ne lit pas le
  domaine ; VPN/PhishZoo sans porte). Justifie le report des resultats reference
  sans re-execution. Preuves : `run04_realistic_domain/invariance_proof/`.
- **TPR IA final (domaine realiste)** : VLM-Claude 199/199, Gemini 199/199, Grok
  198/199, GPT 195/199, Qwen 133/199 (=67%, seul a changer vs .local ou 164/199) ;
  reference inchanges (Phishpedia 84/199, Involution 89/199, PhishIntention 23/199,
  VPN 74/199, EMD 36/199, PhishZoo 86/199). FPR benin sur 200.
- **Rapport experimental final** : `attack/resultat_final.pdf` (11 pages), remplit
  le gabarit `attack/resultat.md` avec les seules donnees disponibles, NOT
  AVAILABLE ailleurs. EXCLUS : validation humaine, juge LLM. Generateur
  `analysis/build_final_report_pdf.py`.

## 2026-09-30 — Re-analyse sans nouvelles experiences

- `analysis/reanalyze.py` (reproductible, ~8 s, aucun appel de modele). Sorties
  dans `analysis/` + `README.md`.
- **Marques communes** : TPR IA vs reel sur les 23 marques generees∩collectees ;
  ecart IA−reel negatif et marque pour tous les detecteurs a reference et Qwen.
- **Bootstrap groupe par marque** (2000 tirages, IC 95%) sur TPR et ecarts. Les
  ecarts IA−reel des detecteurs a reference et de Qwen excluent 0 ; pas les VLM
  frontiere. IC de FPR benin larges (correlation par site).
- **RQ3 par graine x technique** avec bons denominateurs (essais valides) +
  version "changement visible" (A7) : Phishpedia 38/101 (visible 31/83),
  PhishIntention 21/57 (20/48), Involution 27/116 (27/98), VisualPhishNet 8/42
  (7/40), 5 VLM 0/116 (0/98).
- **Intervention logo** : experience conservee, aucune extension Involution ;
  analyse appariee conditionnelle aux 114 echecs -> swap du vrai logo recupere
  **77/114 = 68%** (IC marque 55–79%), controle identite 0/114. NB : le brouillon
  ecrit 76 ; `logo_swap_rq1.csv` donne 77 (a reconcilier).
- **Tokens/durees** : recap des valeurs deja enregistrees ; tokens API =
  estimation echantillon 12 pages (A6), Qwen mesure corpus entier. Aucune
  campagne de latence.

## 2026-09-30 — Rendu canonique unifie et repetabilite (E02)

- **Procedure de rendu unique** : `attack/render_canonical.py`. Le VIEWPORT (CSS
  1280x1024, fige via CDP `Emulation.setDeviceMetricsOverride` car --window-size
  donnait 881 en headless) est SEPARE de l'ETENDUE DE CAPTURE (pleine page via CDP
  `Page.captureScreenshot(captureBeyondViewport=True)`, sans redimensionner la
  fenetre). Config gelee et journalisee (Chrome 154, echelle 1, animations
  coupees, polices web bloquees, hauteur max 8000). Reseau externe bloque et
  journalise ; aucune soumission de formulaire ; aucun appel API pendant le rendu.
  Remplace l'ancien `attack/render.py` qui redimensionnait la fenetre a
  scrollHeight (re-declenchait le layout -> bug ASB/Alaska).
- **ASB/Alaska resolu** : a viewport fixe (1280x1024), Phishpedia et Involution
  identifient CORRECTEMENT les deux. Les 1280x1981 / 1280x2313 du seedset etaient
  l'artefact de la boucle de resize (min-height:100vh) ; le controle d'attaque a
  881 px etait l'artefact inverse (Phishpedia attribuait Alaska a American Express).
- **Repetabilite** : `benchmark/e02_repeatability.py` — 25 cibles (5 controles +
  20 pages, generateurs varies) x 3 rendus, comparaison sur PIXELS DECODES :
  **25/25 pixel-identiques**.
- **Re-rendu complet** : `benchmark/e02_rerender_all.py` -> **374 pages**
  (199 clones + 5 controles + 170 variantes) dans
  `data/runs/run03_canonical_render/`, 0 echec, 66 requetes externes bloquees.
  Manifeste `render_manifest.csv` (dims + SHA-256), config `render_config.json`.
  N'ecrase aucune capture historique.
- **Re-detection a entree fixe** : `benchmark/e02_redetect_canonical.py` — les 204
  clones+controles scores par les 11 configs -> `run03/results/`. Image REELLEMENT
  transmise a l'API conservee (`bench_vlm.py -save_transmitted`) : 204 images +
  `transmitted_index.csv` (mime, dims, empreinte) par VLM.
- **Effet du rendu sur la detection** (`audit/e02_render/compare_report.md`, meme
  domaine, seule variable = rendu) : les detecteurs a reference bougent fort,
  **PhishZoo +30,7 pt de TPR** (43->74%), EMD +4, VisualPhishNet +4, Involution
  +1,5 ; les VLM frontiere peu (Claude -2,5, Gemini -3,0, Grok -0,5, GPT +0,5,
  Qwen 0). Conclusion : la detection des detecteurs a reference est fortement
  dependante du rendu -> un rendu canonique unifie est necessaire a toute
  comparaison valide. Les petites baisses VLM refletent un rendu honnete (viewport
  fixe) qui montre moins de contenu que l'ancien rendu gonfle par resize.
- **bench_vlm.py** : ajout de `-save_transmitted` (+ refactor `_encode_transmitted`)
  pour conserver l'image transmise ; deja capture de provenance d'API (E00).

## 2026-09-29 — Audit du corpus et correction Google (E01)

- **Audit** : `benchmark/audit_corpus.py` (reproductible) -> `audit/`. Ne modifie
  aucune capture, ne relance aucun detecteur (sauf le re-score Google ci-dessous).
- **Correction Google (B1)** appliquee dans `audit/manifest_corrected.csv` :
  `benign/nist.gov__20220129232055` passe de `Unknown/nist.gov` (input.csv) a
  `Google/google.com`, label benin. Capture conservee. `data/bench_full/input.csv`
  et `labels.csv` **non modifies** (correction dans le manifeste corrige, a
  reporter lors d'un re-score complet).
- **Re-score Google sur les 11 configs** (`audit/google_before_after.csv`) :
  corriger le domaine ne retire AUCUN faux positif. Involution, VisualPhishNet,
  EMD, PhishZoo flaguent toujours la page Google sur google.com (similarite
  visuelle sans porte marque->domaine efficace) ; scores bruts identiques a
  l'octet (reproductibilite verifiee). Le denominateur benin **redevient 200**.
- **Doublons exacts** : 17 groupes (`audit/duplicates.csv`), 15 benins + 2
  phishing reels, tous intra-groupe (meme site/horodatages differents, rendu
  byte-identique). Benin deduplique = **180 captures** ; analyse de sensibilite
  du FPR 200 vs 180 dans le rapport.
- **Recouvrement capture<->reference** : 0 (les captures ne sont pas des copies
  des images de reference). Dependance intentionnelle tracee : les clones IA sont
  generes depuis la capture de reference (ancre, exp1_build.py), pas copies.
- **Intersection marques** (recalculee, sans fixer le nombre) : generees 50/50 et
  collectees 49/49 dans la reference, intersection generees∩collectees = 23.
  0 marque hors reference apres normalisation + alias (BMO, BNZ, AT&T, BB&T).
- Livrables : `audit/manifest_corrected.csv`, `alias_table.csv`, `duplicates.csv`,
  `reference_overlaps.csv`, `brand_intersection.json`, `google_before_after.csv`,
  `audit_report.md`, `google_rerun/`.

## 2026-09-29 — Gel du protocole (E00)

- **Registre des configurations** cree : `provenance/build_config_registry.py`
  produit `config_registry.{json,md}`, `file_hashes.csv`, `prompts/`. Panel
  principal = 6 configs a reference reellement executees + 5 VLM.
- **DynaPhish exclu du panel** : aucune execution historique (cf.
  `docs/author_checks_memo.pdf`, A3-A4). Figurer au panel exigerait un run
  independant avec ses propres sorties. Ses poids sont byte-identiques a ceux de
  PhishIntention, ce qui n'est pas une preuve de decisions identiques.
- **Provenance des commits** : les commits amont n'ont pas ete enregistres et ne
  sont PAS reconstruits. Le code vendorise conserve EST la reference d'execution.
- **Capture de provenance d'API** ajoutee a `benchmark/bench_vlm.py` : chaque
  appel ecrit desormais `<sortie>_provenance.jsonl` (id demande, id retourne,
  request id, date UTC). Les runs historiques n'ont pas ces champs -> `unknown`
  dans le registre, jamais deduit du nom du modele.
- **Contrats verifies** (detail dans `config_registry.md`) :
  - *Pas de fuite de verite terrain* : **CERTIFIE**. Le VLM ne recoit que le
    prompt systeme, le domaine et les octets de l'image ; ni la marque attendue,
    ni le label, ni le chemin (`ai_gpt`/`benign`) n'entrent dans l'appel.
  - *Separation des sorties* : **PARTIEL**. `bench_vlm` n'ecrit `pred_brand` que
    si `is_phishing=1` (la marque reconnue reste toutefois dans `note`) ; un score
    absent est mappe a `0.0` (confusion abstention/benin, cf. A5) ; pas de colonne
    d'etat d'execution distincte. Specification cible : trois axes separes
    `brand_recognition` / `pipeline_decision` / `run_state`.

## Corrections anterieures (retro-consignees)

- **Seuils Involution et EMD** : Involution 0.83 (valeur de Phishpedia reprise par
  erreur) -> **0.70** ; EMD -> **0.94**. Recalcule sans re-executer via
  `benchmark/rethreshold.py` (verifie identique a un vrai re-run). Detail
  `benchmark/README.md`. Verifie coherent RQ1/RQ3 : `is_phishing == (raw_score >=
  seuil)` sur 696/696 lignes.
- **Etiquette meta de Qwen** : `benchmark/bench_vlm.py` ecrivait
  "VLM detector via OpenRouter" pour un modele servi en local par Ollama. Corrige
  (reflete le provider reel) ; les 6 `vlm_qwen_meta.json` deja produits corriges.
- **Point ouvert — `data/bench_full/input.csv:549`** : la page
  `benign/nist.gov__20220129232055` (page d'accueil Google, verifiee visuellement)
  est etiquetee `Google/google.com/benin` dans `labels.csv` mais encore
  `Unknown/nist.gov` dans `input.csv`. Non corrige : demande un re-score. Impact
  = un faux positif chez Involution, PhishZoo, VisualPhishNet, EMD.
- **Point ouvert — `_provenance.json` perime** : annonce des seuils Involution
  0.83 / EMD 0.60 anterieurs a la correction ci-dessus, en contradiction avec les
  CSV livres. A regenerer ou retirer.
