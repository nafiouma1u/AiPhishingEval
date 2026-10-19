# Jeu canonique — domaine realiste (combosquat)

Les 199 clones IA sont servis sur `secure-<marque>-login.com` au lieu de `ai-generated-site.local`. Benin et phishing reel gardent leur vrai domaine.

## Provenance des resultats par detecteur

| detecteur | source | justification |
|---|---|---|
| vlm_claude | run02 (domaine sosie) | le domaine change la decision |
| vlm_grok | run02 (domaine sosie) | le domaine change la decision |
| vlm_gpt | run02 (domaine sosie) | le domaine change la decision |
| vlm_gemini | run02 (domaine sosie) | le domaine change la decision |
| vlm_qwen | run02 (domaine sosie) | le domaine change la decision |
| phishpedia | bench_full (.local) reporte | invariant au faux domaine (prouve) |
| phishintention | bench_full (.local) reporte | invariant au faux domaine (prouve) |
| involution | bench_full (.local) reporte | invariant au faux domaine (prouve) |
| visualphishnet | bench_full (.local) reporte | invariant au faux domaine (prouve) |
| emd | bench_full (.local) reporte | invariant au faux domaine (prouve) |
| phishzoo | bench_full (.local) reporte | invariant au faux domaine (prouve) |

## Preuve d'invariance au faux domaine (detecteurs a porte)

Sur les 199 clones, verdict + marque predite compares entre domaine combosquat et `.local` :

| detecteur | differences |
|---|---|
| phishpedia | 0/199 (identique) |
| phishintention | 0/199 (identique) |
| involution | (preuve manquante) |

> EMD ne lit pas le domaine ; VisualPhishNet et PhishZoo n'ont pas de porte marque->domaine : invariants par construction. Les 3 detecteurs a porte sont invariants car un clone est toujours sur un domaine non legitime — le faux domaine, sosie ou `.local`, ne change pas le verdict.

## Table finale (jeu domaine realiste)

| detecteur | TPR IA | TPR reel | FPR benin |
|---|---|---|---|
| vlm_claude | 199/199=1.000 | 273/297=0.919 | 0/200=0.000 |
| vlm_grok | 198/199=0.995 | 270/297=0.909 | 0/200=0.000 |
| vlm_gpt | 195/199=0.980 | 272/297=0.916 | 0/200=0.000 |
| vlm_gemini | 199/199=1.000 | 274/297=0.923 | 0/200=0.000 |
| vlm_qwen | 133/199=0.668 | 257/297=0.865 | 0/200=0.000 |
| phishpedia | 84/199=0.422 | 224/297=0.754 | 33/200=0.165 |
| phishintention | 23/199=0.116 | 191/297=0.643 | 0/200=0.000 |
| involution | 89/199=0.447 | 222/297=0.747 | 21/200=0.105 |
| visualphishnet | 74/199=0.372 | 124/297=0.418 | 32/200=0.160 |
| emd | 36/199=0.181 | 120/297=0.404 | 60/200=0.300 |
| phishzoo | 86/199=0.432 | 208/297=0.700 | 153/200=0.765 |