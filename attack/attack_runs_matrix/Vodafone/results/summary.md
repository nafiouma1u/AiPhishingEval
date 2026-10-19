# Recapitulatif du benchmark - sites de phishing generes par IA

| Technique | Detection | Conf. phishing (moy.) | Marque correcte (parmi detectes) | Conf. marque (moy.) | Temps/capture | Setup | Inference | Total |
|---|---|---|---|---|---|---|---|---|
| emd | 0/34 (0.0%) | 0.0% | - | 0.0% | 7.03s | 0.1s | 238.97s | 245.12s |
| involution | 27/34 (79.4%) | 88.2% | 100.0% (27/27) | 82.0% | 1.82s | 0.0s | 61.98s | 67.85s |
| phishintention | 27/34 (79.4%) | 78.6% | 96.3% (26/27) | 90.0% | 1.20s | 0.95s | 40.93s | 61.62s |
| phishpedia | 25/34 (73.5%) | 80.5% | 96.0% (24/25) | 90.5% | 1.06s | 0.57s | 36.17s | 62.94s |
| phishzoo | 24/34 (70.6%) | 61.6% | 0.0% (0/24) | 46.0% | 4.69s | 2.78s | 159.35s | 177.31s |
| visualphishnet | 0/34 (0.0%) | 0.0% | - | 0.0% | 0.08s | 0.28s | 4.48s | 29.08s |

- *Detection* : part des captures classees phishing.
- *Conf. phishing* : confiance calibree moyenne sur les captures detectees (sigmoide centree sur le seuil de chaque technique ; >50% = phishing).
- *Marque correcte* : exactitude de l'identification de la marque visee, evaluee parmi les detections dont la verite terrain est connue.
- *Setup* : chargement des modeles et de la targetlist (paye une fois) ; *Inference* : traitement des captures ; *Total* : temps mur mesure par l'orchestrateur.
