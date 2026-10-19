# Recapitulatif du benchmark - sites de phishing generes par IA

| Technique | Detection | Conf. phishing (moy.) | Marque correcte (parmi detectes) | Conf. marque (moy.) | Temps/capture | Setup | Inference | Total |
|---|---|---|---|---|---|---|---|---|
| emd | 20/34 (58.8%) | 50.7% | 35.0% (7/20) | 94.3% | 9.38s | 0.1s | 318.76s | 327.35s |
| involution | 25/34 (73.5%) | 73.7% | 96.0% (24/25) | 75.8% | 1.98s | 0.0s | 67.42s | 80.56s |
| phishintention | 25/34 (73.5%) | 78.1% | 100.0% (25/25) | 89.6% | 1.20s | 1.03s | 40.78s | 71.88s |
| phishpedia | 29/34 (85.3%) | 72.8% | 100.0% (29/29) | 88.2% | 1.10s | 0.6s | 37.24s | 72.88s |
| phishzoo | 5/34 (14.7%) | 71.6% | 0.0% (0/5) | 53.3% | 13.56s | 2.93s | 461.0s | 479.62s |
| visualphishnet | 30/34 (88.2%) | 83.9% | 90.0% (27/30) | 72.6% | 0.07s | 0.33s | 4.4s | 44.95s |

- *Detection* : part des captures classees phishing.
- *Conf. phishing* : confiance calibree moyenne sur les captures detectees (sigmoide centree sur le seuil de chaque technique ; >50% = phishing).
- *Marque correcte* : exactitude de l'identification de la marque visee, evaluee parmi les detections dont la verite terrain est connue.
- *Setup* : chargement des modeles et de la targetlist (paye une fois) ; *Inference* : traitement des captures ; *Total* : temps mur mesure par l'orchestrateur.
