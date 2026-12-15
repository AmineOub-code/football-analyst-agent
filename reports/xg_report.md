# Modèle xG : rapport d'évaluation

Rapport généré par `python -m football_agent.ml.train`. Ne pas modifier à la main.

Modèle retenu en validation croisée : **logistic_regression**. Penaltys : taux de conversion observé de 72.1%, hors modèle.

## Test sur l'Euro 2024 (compétition jamais vue à l'entraînement, penaltys exclus)

| Modèle | Log-loss ↓ | Brier ↓ | ROC-AUC ↑ | ECE ↓ | xG total | Buts réels |
| --- | --- | --- | --- | --- | --- | --- |
| Notre modèle | 0.2378 | 0.0654 | 0.7619 | 0.0194 | 117.2 | 98 |
| xG StatsBomb (référence) | 0.2251 | 0.0615 | 0.7867 | 0.0185 | 111.4 | 98 |
| Taux moyen constant | 0.2741 | 0.0708 | 0.5 | 0.036 | 144.9 | 98 |

## Validation croisée (5 plis groupés par match, Ligue 1 + Coupe du monde 2022)

| Modèle | Log-loss | Brier | ROC-AUC | ECE |
| --- | --- | --- | --- | --- |
| logistic_regression | 0.2759 | 0.0797 | 0.8139 | 0.0085 |
| gradient_boosting | 0.2812 | 0.0807 | 0.7978 | 0.0115 |

## Calibration sur le jeu de test

![Calibration](xg_calibration.png)

| xG moyen du groupe | Taux de but observé | Tirs |
| --- | --- | --- |
| 0.010 | 0.012 | 163 |
| 0.019 | 0.025 | 163 |
| 0.028 | 0.025 | 163 |
| 0.040 | 0.037 | 163 |
| 0.057 | 0.061 | 163 |
| 0.083 | 0.098 | 163 |
| 0.139 | 0.092 | 163 |
| 0.343 | 0.252 | 163 |
