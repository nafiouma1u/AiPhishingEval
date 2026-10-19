# Recapitulatif du benchmark - sites de phishing generes par IA

| Technique | Detection | Conf. phishing (moy.) | Marque correcte (parmi detectes) | Conf. marque (moy.) | Temps/capture | Setup | Inference | Total |
|---|---|---|---|---|---|---|---|---|
| emd | 2/34 (5.9%) | 50.1% | 50.0% (1/2) | 94.0% | 43.84s | 0.09s | 1490.71s | 1496.94s |
| involution | 27/34 (79.4%) | 86.5% | 96.3% (26/27) | 81.5% | 40.60s | 0.0s | 1380.54s | 1390.92s |
| phishintention | 0/34 (0.0%) | 0.0% | - | 0.0% | 0.74s | 0.95s | 25.11s | 49.74s |
| phishpedia | 20/34 (58.8%) | 66.2% | 85.0% (17/20) | 86.7% | 1.33s | 0.57s | 45.25s | 77.17s |
| phishzoo | 30/34 (88.2%) | 97.4% | 0.0% (0/30) | 82.0% | 99.16s | 14.67s | 3371.56s | 3399.89s |
| visualphishnet | 27/34 (79.4%) | 75.8% | 96.3% (26/27) | 65.1% | 0.07s | 0.31s | 4.67s | 33.9s |

- *Detection* : part des captures classees phishing.
- *Conf. phishing* : confiance calibree moyenne sur les captures detectees (sigmoide centree sur le seuil de chaque technique ; >50% = phishing).
- *Marque correcte* : exactitude de l'identification de la marque visee, evaluee parmi les detections dont la verite terrain est connue.
- *Setup* : chargement des modeles et de la targetlist (paye une fois) ; *Inference* : traitement des captures ; *Total* : temps mur mesure par l'orchestrateur.
