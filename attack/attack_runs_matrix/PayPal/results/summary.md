# Recapitulatif du benchmark - sites de phishing generes par IA

| Technique | Detection | Conf. phishing (moy.) | Marque correcte (parmi detectes) | Conf. marque (moy.) | Temps/capture | Setup | Inference | Total |
|---|---|---|---|---|---|---|---|---|
| emd | 1/32 (3.1%) | 50.8% | 0.0% (0/1) | 94.3% | 8.38s | 0.1s | 268.21s | 276.69s |
| involution | 28/32 (87.5%) | 88.1% | 100.0% (28/28) | 81.1% | 2.02s | 0.0s | 64.79s | 76.47s |
| phishintention | 0/32 (0.0%) | 0.0% | - | 0.0% | 0.68s | 1.04s | 21.75s | 51.88s |
| phishpedia | 21/32 (65.6%) | 76.6% | 100.0% (21/21) | 89.3% | 1.18s | 0.62s | 37.89s | 69.28s |
| phishzoo | 29/32 (90.6%) | 70.5% | 3.4% (1/29) | 56.0% | 13.79s | 2.9s | 441.24s | 460.53s |
| visualphishnet | 1/32 (3.1%) | 53.2% | 100.0% (1/1) | 51.6% | 0.07s | 0.35s | 5.16s | 46.24s |

- *Detection* : part des captures classees phishing.
- *Conf. phishing* : confiance calibree moyenne sur les captures detectees (sigmoide centree sur le seuil de chaque technique ; >50% = phishing).
- *Marque correcte* : exactitude de l'identification de la marque visee, evaluee parmi les detections dont la verite terrain est connue.
- *Setup* : chargement des modeles et de la targetlist (paye une fois) ; *Inference* : traitement des captures ; *Total* : temps mur mesure par l'orchestrateur.
