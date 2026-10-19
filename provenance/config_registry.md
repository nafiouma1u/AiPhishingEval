# Registre des configurations (gel du protocole E00)

Genere 2026-09-29T13:20:38Z. Machine : Mac15,10, Darwin 23.6.0, Python 3.13.13.

Registre de gel du protocole (E00). Panel principal = 6 configs a reference reellement executees + 5 VLM. DynaPhish EXCLU du panel : aucune execution historique (docs/author_checks_memo.pdf), necessiterait un run independant avec ses propres sorties.

**Provenance** — Le code vendorise conserve est la reference de l'execution historique ; les commits amont n'ont pas ete enregistres et ne sont PAS reconstruits.

## Panel

| id | famille | interfaces (capture/domaine/html/ref/interaction) | liste ref | seuil | detecteur complet ? |
|---|---|---|---|---|---|
| phishpedia | reference-based | O/O/-/O/- | data/targetlist/expand277 | 0.83 | oui |
| phishintention | reference-based | O/O/O/O/- | data/targetlist/expand277 | 0.83 | oui |
| involution | reference-based | O/O/-/O/- | data/targetlist/expand277 | 0.7 | oui |
| visualphishnet | reference-based | O/O/-/O/- | data/targetlist/merge277 | 1.0 | non |
| emd | reference-based | O/-/-/O/- | data/targetlist/merge277 | 0.94 | non |
| phishzoo | reference-based | O/-/O/O/- | data/targetlist/expand277 | 40.0 | non |
| vlm_claude | vlm | O/O/-/-/- | - | - | oui |
| vlm_grok | vlm | O/O/-/-/- | - | - | oui |
| vlm_gpt | vlm | O/O/-/-/- | - | - | oui |
| vlm_gemini | vlm | O/O/-/-/- | - | - | oui |
| vlm_qwen | vlm | O/O/-/-/- | - | - | oui |

Configs de similarite visuelle (non detecteurs complets) : visualphishnet, emd, phishzoo.

## VLM — provenance d'API

| id | modele demande | fournisseur | modele retourne | request id | date UTC |
|---|---|---|---|---|---|
| vlm_claude | `anthropic/claude-sonnet-4.5` | openrouter | unknown (non capture historiquement) | unknown (non capture historiquement) | unknown (non capture historiquement) |
| vlm_grok | `x-ai/grok-4.5` | openrouter | unknown (non capture historiquement) | unknown (non capture historiquement) | unknown (non capture historiquement) |
| vlm_gpt | `openai/gpt-4o` | openrouter | unknown (non capture historiquement) | unknown (non capture historiquement) | unknown (non capture historiquement) |
| vlm_gemini | `google/gemini-2.5-pro` | openrouter | unknown (non capture historiquement) | unknown (non capture historiquement) | unknown (non capture historiquement) |
| vlm_qwen | `qwen2.5vl:7b` | ollama | unknown (non capture historiquement) | unknown (non capture historiquement) | unknown (non capture historiquement) |

> Les champs `unknown` n'ont pas ete captures a l'execution historique et ne sont pas deduits du nom du modele. Le run sosie v2 et les suivants les capturent (voir CHANGELOG).

## Exclusions

- **dynaphish** : jamais execute historiquement ; poids byte-identiques a PhishIntention ; requiert un run independant pour figurer au panel.

## Contrats verifies

### no_ground_truth_leak — CERTIFIE
- **evidence** : benchmark/bench_vlm.py:query_vlm n'envoie que SYSTEM + domaine + octets de l'image (data URI). true_brand ne sert qu'a ecrire la ligne de sortie ; scr_path (qui revele ai_gpt/benign/generateur) n'entre pas dans l'appel ; l'image est transmise en base64, pas par chemin. Temperature 0.

### output_separation — PARTIEL — a corriger
- **issue_1** : bench_vlm.py n'ecrit pred_brand que si is_phishing=1 : une marque reconnue sur un verdict benin est perdue. Reconnaissance de marque et decision doivent etre stockees separement.
- **issue_2** : confidence.py mappe un score absent a phishing_confidence=0.0, ce qui confond 'abstention' et 'benin' (cf. author_checks_memo A5).
- **issue_3** : Pas de colonne d'ETAT d'execution distincte (terminee/partielle/echouee/interface non supportee) ; l'etat est encode dans 'note'.
- **go_forward** : Les futurs runs doivent ecrire trois axes distincts : brand_recognition {correct|other|unknown|none}, pipeline_decision {phishing|benign|abstain|no_result}, run_state {ok|partial|failed|unsupported_interface}.

### verdict_not_blindly_score_ge_threshold — NOTE
- **detail** : Une porte de domaine (Phishpedia/PhishIntention/Involution) ou une sortie anticipee (CRP de PhishIntention) peut donner benin malgre score>=seuil. Ne pas reconstruire le verdict par score>=seuil seul ; utiliser la colonne is_phishing du detecteur.
