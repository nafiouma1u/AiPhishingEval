# Re-analyse sans nouvelles experiences

Tout provient des CSV sauvegardes. Aucun appel de modele, aucune campagne.
Reproductible : `python analysis/reanalyze.py` (~8 s ; bootstrap 2000 tirages,
graine fixe 20260930).

## 1. Marques communes (`common_brands.csv`)
TPR par detecteur restreint aux **23 marques a la fois generees et collectees**,
pour comparer IA vs reel sur les MEMES marques. L'ecart IA−reel y est negatif et
marque pour tous les detecteurs a reference (Phishpedia −0,40, PhishIntention
−0,60, Involution −0,26, EMD −0,29, PhishZoo −0,21) et pour Qwen (−0,20) ;
positif et faible pour les VLM frontiere (+0,04 a +0,06).

## 2. Intervalles bootstrap groupes par marque (`bootstrap_ci.csv`)
IC 95% percentile, reechantillonnage des **marques** avec remise (les pages d'une
marque sont correlees). Sur TPR IA, TPR reel, FPR benin et l'ecart IA−reel.
Les ecarts IA−reel des detecteurs a reference et de Qwen **excluent 0** ; ceux des
VLM frontiere non. Les IC de FPR benin sont larges (peu de sites benins, forte
correlation par site — ex. Involution [0,03 ; 0,89]).

## 3. RQ3 par graine et technique (`rq3_by_seed.csv`, `rq3_pooled.csv`)
Denominateurs corrects = essais valides (appliques ET fidelite ≥ 0,5). Poole par
detecteur, avec la version **changement visible** (A7) en regard :

| detecteur | evasion (retenus) | evasion (visible) |
|---|---|---|
| Phishpedia | 38/101 = 38% | 31/83 = 37% |
| PhishIntention | 21/57 = 37% | 20/48 = 42% |
| Involution | 27/116 = 23% | 27/98 = 28% |
| VisualPhishNet | 8/42 = 19% | 7/40 = 18% |
| les 5 VLM | 0/116 = 0% | 0/98 = 0% |

## 4. Intervention logo (`logo_intervention.md`)
Experience existante conservee (captures, adaptateur, sorties valides) ; **aucune
extension d'Involution**. Analyse APPARIEE, **conditionnelle aux 114 echecs
selectionnes** (clones que Phishpedia manque) : reinjecter le vrai logo restaure
la detection **77/114 = 68%** (IC marque 55–79%), le controle identite **0/114**.
L'ecart isole le logo comme cause de l'echec.

## 5. Tokens et durees (`cost_recap.csv`)
Deja enregistres, aucune campagne de latence, aucun profileur, aucune cascade.
Tokens des VLM d'API = estimation sur echantillon de 12 pages (A6) ; Qwen mesure
sur le corpus entier (696). Durees = `inference_time_s` des meta. RQ2 peut rester
une section descriptive courte, ces valeurs etant clairement identifiees comme
estimations.

## A reconcilier
- Intervention logo : cette re-analyse compte **77** clones recuperes par swap ;
  le brouillon du papier ecrit **76**. Ecart d'un clone, probablement une version
  de run differente — a trancher en fixant la source (`logo_swap_rq1.csv` donne 77).
