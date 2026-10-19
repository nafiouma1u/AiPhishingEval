# Recapitulatif du benchmark - sites de phishing generes par IA

| Technique | Detection | Conf. phishing (moy.) | Marque correcte (parmi detectes) | Conf. marque (moy.) | Temps/capture | Setup | Inference | Total |
|---|---|---|---|---|---|---|---|---|
| emd | 27/34 (79.4%) | 51.3% | 0.0% (0/27) | 94.5% | 8.32s | 0.1s | 282.78s | 287.19s |
| involution | 19/34 (55.9%) | 89.9% | 100.0% (19/19) | 82.5% | 1.83s | 0.0s | 62.18s | 67.84s |
| phishintention | 13/34 (38.2%) | 74.4% | 100.0% (13/13) | 88.5% | 1.44s | 0.94s | 48.92s | 70.21s |
| phishpedia | 13/34 (38.2%) | 64.2% | 30.8% (4/13) | 86.2% | 1.53s | 0.57s | 52.08s | 78.07s |
| phishzoo | 12/34 (35.3%) | 78.2% | 0.0% (0/12) | 63.5% | 4.51s | 2.85s | 153.35s | 166.75s |
| visualphishnet | 0/34 (0.0%) | 0.0% | - | 0.0% | 0.07s | 0.32s | 4.42s | 27.27s |

- *Detection* : part des captures classees phishing.
- *Conf. phishing* : confiance calibree moyenne sur les captures detectees (sigmoide centree sur le seuil de chaque technique ; >50% = phishing).
- *Marque correcte* : exactitude de l'identification de la marque visee, evaluee parmi les detections dont la verite terrain est connue.
- *Setup* : chargement des modeles et de la targetlist (paye une fois) ; *Inference* : traitement des captures ; *Total* : temps mur mesure par l'orchestrateur.
