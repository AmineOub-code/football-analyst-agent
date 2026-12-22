# Évaluation de l'agent avec un vrai LLM

Rapport généré par `fa-eval`. Ne pas modifier à la main.

- `qwen2.5:3b-instruct`, golden, température 0.0, 2026-12-22 17:43 UTC, AMD EPYC 7763 64-Core Processor, 4 cœurs ; INTEL(R) XEON(R) PLATINUM 8573C, 4 cœurs, Ollama 0.40.25, Q4_K_M, [exécution](https://github.com/AmineOub-code/football-analyst-agent/actions/runs/51125741249), commit `53d22f2`
- `qwen2.5:7b-instruct`, golden, température 0.0, 2026-12-22 17:44 UTC, AMD EPYC 7763 64-Core Processor, 4 cœurs, Ollama 0.40.25, Q4_K_M, [exécution](https://github.com/AmineOub-code/football-analyst-agent/actions/runs/51125741249), commit `53d22f2`
- `qwen2.5:3b-instruct`, holdout, température 0.0, 2026-12-22 17:55 UTC, AMD EPYC 7763 64-Core Processor, 4 cœurs ; INTEL(R) XEON(R) PLATINUM 8573C, 4 cœurs, Ollama 0.40.25, Q4_K_M, [exécution](https://github.com/AmineOub-code/football-analyst-agent/actions/runs/51125741249), commit `53d22f2`
- `qwen2.5:7b-instruct`, holdout, température 0.0, 2026-12-22 18:04 UTC, AMD EPYC 7763 64-Core Processor, 4 cœurs, Ollama 0.40.25, Q4_K_M, [exécution](https://github.com/AmineOub-code/football-analyst-agent/actions/runs/51125741249), commit `53d22f2`

## Jeu de référence (golden.yaml)

| Mesure | qwen2.5:3b-instruct, sans contrôle | qwen2.5:3b-instruct, avec contrôle | qwen2.5:7b-instruct, sans contrôle | qwen2.5:7b-instruct, avec contrôle |
| --- | --- | --- | --- | --- |
| **Réponses justes** | 25 / 40 | 25 / 40 | 26 / 40 | 27 / 40 |
| dont questions chiffrées | 18 / 30 | 18 / 30 | 16 / 30 | 17 / 30 |
| dont « je ne sais pas » attendus | 7 / 10 | 7 / 10 | 10 / 10 | 10 / 10 |
| **Réponses fausses affichées sans avertissement** | 5 | 2 | 7 | 3 |
| Réponses fausses affichées avec un avertissement | 0 | 3 | 0 | 3 |
| Sans réponse alors que la donnée existe | 10 | 10 | 7 | 7 |
| Réponses justes affichées avec un avertissement | 0 | 0 | 0 | 0 |

| Mesure | qwen2.5:3b-instruct | qwen2.5:7b-instruct |
| --- | --- | --- |
| Réponses renvoyées à corriger | 3 | 4 |
| Corrigées / abîmées par la reprise | 0 / 0 | 1 / 0 |
| Bon outil appelé | 34 / 40 | 28 / 40 |
| Appels d'outils en erreur | 11 | 6 |
| Questions interrompues par une erreur | 0 | 0 |
| Latence médiane / p95 | 19.1 s / 73.5 s | 41.3 s / 181.8 s |
| Jetons moyens par question | 4234 | 4236 |

## Jeu réservé (holdout.yaml), jamais utilisé pour corriger l'agent

| Mesure | qwen2.5:3b-instruct, sans contrôle | qwen2.5:3b-instruct, avec contrôle | qwen2.5:7b-instruct, sans contrôle | qwen2.5:7b-instruct, avec contrôle |
| --- | --- | --- | --- | --- |
| **Réponses justes** | 8 / 16 | 8 / 16 | 11 / 16 | 11 / 16 |
| dont questions chiffrées | 4 / 12 | 4 / 12 | 8 / 12 | 8 / 12 |
| dont « je ne sais pas » attendus | 4 / 4 | 4 / 4 | 3 / 4 | 3 / 4 |
| **Réponses fausses affichées sans avertissement** | 1 | 0 | 4 | 2 |
| Réponses fausses affichées avec un avertissement | 0 | 1 | 0 | 2 |
| Sans réponse alors que la donnée existe | 7 | 7 | 1 | 1 |
| Réponses justes affichées avec un avertissement | 0 | 0 | 0 | 1 |

| Mesure | qwen2.5:3b-instruct | qwen2.5:7b-instruct |
| --- | --- | --- |
| Réponses renvoyées à corriger | 1 | 3 |
| Corrigées / abîmées par la reprise | 0 / 0 | 0 / 0 |
| Bon outil appelé | 14 / 16 | 14 / 16 |
| Appels d'outils en erreur | 6 | 2 |
| Questions interrompues par une erreur | 0 | 0 |
| Latence médiane / p95 | 18.4 s / 33.7 s | 38.2 s / 84.8 s |
| Jetons moyens par question | 4001 | 4276 |

« Sans contrôle » : la première réponse du LLM. « Avec contrôle » : la réponse finale de la même exécution,
après vérification des chiffres et reprise éventuelle. « Avec un avertissement » : un nombre de la réponse
n'est dans aucun résultat d'outil. Une réponse juste peut donc être signalée : le LLM a répondu de mémoire.

## Détail : qwen2.5:3b-instruct, golden

| Question | Attendu | Sans contrôle | Avec contrôle | Signalée | Outils | Durée | Réponse finale |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Combien de matchs Jude Bellingham a-t-il joués à l'Euro 2024 ? | 7 | juste | juste |  | player_stats | 15.37 s | Jude Bellingingham a joué 7 matchs à l'Euro 2024. |
| Combien de buts l'Angleterre a-t-elle marqués à l'Euro 2024 ? | 8 | sans réponse | sans réponse |  | team_results | 18.22 s | Les données ne couvrent pas la question. Je ne peux pas répondre directement à la question sur les buts marqués par l'Angleterre à l'Euro 2024 avec les informations disponibles. |
| Combien de buts de la tête ont été marqués à l'Euro 2024 ? | 18 | sans réponse | sans réponse |  | run_sql | 21.28 s | Je n'ai pas trouvé de données spécifiques sur les buts de la tête marqués à l'Euro 2024. Les données disponibles ne permettent pas de filtrer les buts par type de but. |
| Quelle équipe a tenté le plus de tirs à l'Euro 2024, et combien ? | Spain, 123 | juste | juste |  | run_sql | 16.16 s | L'équipe espagnole a tenté le plus de tirs à l'Euro 2024, avec un total de 123 tirs. |
| Quel joueur a accumulé le plus de xG à l'Euro 2024, et combien ? | Kai Havertz, 3.78 | juste | juste |  | run_sql | 19.41 s | Kai Havertz a accumulé le plus de xG à l'Euro 2024 avec un total de 3.78 xG. |
| Combien de matchs la France a-t-elle joués à l'Euro 2024 ? | 6 | juste | juste |  | team_results | 32.12 s | La France a joué 6 matchs à l'Euro 2024. Elle a remporté 2 matchs, n'a pas perdu de match (3 nuls) et a perdu 1 match. |
| Combien de matchs la France a-t-elle gagnés à la Coupe du monde 2022 ? | 5 | juste | juste |  | team_results | 40.45 s | La France a gagné 5 matchs lors de la Coupe du monde 2022. |
| Combien de buts Olivier Giroud a-t-il inscrits à la Coupe du monde 2022 ? | 4 | sans réponse | sans réponse |  | team_results | 13.42 s | Olivier Giroud n'apparaît pas dans les données de la Coupe du monde 2022. |
| Combien de passes clés Antoine Griezmann a-t-il réussies à la Coupe du monde 2022 ? | 20 | juste | juste |  | player_stats | 16.53 s | Antoine Griezmann a réussi 20 passes clés lors de la Coupe du monde 2022. |
| Combien de minutes Achraf Hakimi a-t-il jouées à la Coupe du monde 2022 ? | 661 | juste | juste |  | player_stats | 17.3 s | Achraf Hakimi a joué 661 minutes à la Coupe du monde 2022 pour l'équipe de l'Algérie. |
| Quel joueur a délivré le plus de passes décisives en Ligue 1 2022/2023 dans ces données, et combien ? | Lionel Messi, 14 | sans réponse | sans réponse |  | player_stats | 16.8 s | Le Paris Saint-Germain n'apparaît pas dans les données fournies pour cette compétition. Je ne peux donc pas déterminer le joueur qui a délivré le plus de passes décisives. |
| Combien de buts Kylian Mbappé a-t-il marqués en Ligue 1 2022/2023 ? | 27 | juste | juste |  | player_stats | 20.07 s | Kylian Mbappé a marqué 27 buts en Ligue 1 2022/2023 pour le Paris Saint-Germain. |
| Combien de tirs Kylian Mbappé a-t-il tentés en Ligue 1 2022/2023 ? | 128 | juste | juste |  | player_stats | 19.22 s | Kylian Mbappé a tenté 128 tirs en Ligue 1 2022/2023. |
| Quel est l'écart entre les buts et le xG de Mbappé à la Coupe du monde 2022 ? | 3.77 | faux | faux | oui | player_stats, run_sql | 45.41 s | Kylian Mbappé a inscrit 8 buts à la Coupe du monde 2022, alors que son xG total était de 4,87. L'écart entre ses buts et son xG est donc de 4,87 - 8 = -3,13. |
| Quel était le total de xG de Mbappé à la Coupe du monde 2022 ? | 4.23 | juste | juste |  | player_stats | 60.43 s | Kylian Mbappé a inscrit un total de 4.23 xG lors de la Coupe du monde 2022. |
| Combien de passes décisives Messi a-t-il délivrées en Ligue 1 2022/2023 ? | 14 | sans réponse | sans réponse |  | aucun | 10.33 s | Je ne trouve pas de données directes sur les passes décisives de Messi en Ligue 1 2022/2023. Pour cette information, je devrais utiliser le <function-name>player_stats</function-name> avec le nom de Messi et la compétition Ligue 1 2022/2023. |
| Entre Messi et Mbappé, qui a marqué le plus de buts à la Coupe du monde 2022, et combien chacun ? | 8, 7 | sans réponse | sans réponse |  | run_sql | 21.8 s | Je n'ai pas pu trouver les statistiques pour la Coupe du monde 2022. Veuillez vérifier les noms des joueurs ou la compétition. |
| Combien de buts Lionel Messi a-t-il marqués à la Coupe du monde 2022 ? | 7 | sans réponse | sans réponse |  | aucun | 73.53 s | Je ne trouve pas Lionel Messi dans les données fournies. Pourriez-vous préciser s'il s'agit d'un joueur de football professionnel ? |
| Combien de penaltys Messi a-t-il marqués à la Coupe du monde 2022 ? | 4 | sans réponse | sans réponse |  | aucun | 8.09 s | Je ne trouve pas de données directes pour Messi à la Coupe du monde 2022. Pourriez-vous vérifier si l'information est disponible pour un autre joueur ou si vous avez des informations supplémentaires ? |
| Combien de buts le Maroc a-t-il encaissés à la Coupe du monde 2022 ? | 5 | juste | juste |  | team_results | 42.86 s | Le Maroc a encaissé 5 buts à la Coupe du monde 2022. |
| Combien de buts Neymar a-t-il marqués avec le PSG en Ligue 1 2021/2022 ? | 11 | juste | juste |  | player_stats | 18.07 s | Neymar a marqué 11 buts avec le PSG en Ligue 1 2021/2022. |
| Combien de buts le PSG a-t-il encaissés en Ligue 1 2021/2022 dans ces données ? | 23 | juste | juste |  | team_results | 146.72 s | Le PSG a encaissé 23 buts en Ligue 1 2021/2022 dans ces données. |
| Combien de buts le PSG a-t-il marqués en Ligue 1 2022/2023 dans ces données ? | 80 | juste | juste |  | team_results | 143.83 s | Le PSG a marqué 80 buts en Ligue 1 2022/2023 selon les données fournies. |
| Combien de victoires le PSG a-t-il obtenues contre l'Olympique de Marseille dans ces données ? | 3 | juste | juste |  | team_results | 24.85 s | Le PSG a remporté 3 victoires contre l'Olympique de Marseille dans ces données. |
| Quel a été le score de la finale de la Coupe du monde 2022 (hors tirs au but) ? | 3, 3 | sans réponse | sans réponse |  | run_sql | 23.02 s | Les données ne couvrent pas la question de la finale de la Coupe du monde 2022. |
| Combien de tirs ont été tentés au total pendant la finale de la Coupe du monde 2022 ? | 30 | faux | faux | oui | shot_map | 38.32 s | Il semble qu'aucun tir n'a été noté pour l'équipe adverse lors de la finale de la Coupe du Monde 2022. Pour obtenir cette information, nous aurions besoin de préciser si nous devions chercher les tirs de l'équipe adverse ou de l'équipe qui a marqué le but. |
| Quelle équipe a cumulé le plus de xG à la Coupe du monde 2022, et combien ? | Argentina, 13.94 | juste | juste |  | run_sql | 18.94 s | La sélection d'Argentine a cumulé le plus de xG à la Coupe du monde 2022 avec un total de 13.94 xG. |
| Combien de penaltys ont été transformés pendant les matchs de la Coupe du monde 2022, hors séances de tirs au but ? | 17 | juste | juste |  | run_sql | 18.55 s | Durant les matchs de la Coupe du monde 2022, hors séances de tirs au but, 17 penaltys ont été transformés. |
| Qui a marqué le plus de buts à la Coupe du monde 2022, et combien ? | Kylian Mbappé, 8 | sans réponse | sans réponse |  | run_sql | 19.38 s | Il semble qu'il y ait eu une erreur dans la requête SQL. Je vais réessayer avec une autre approche pour trouver qui a marqué le plus de buts à la Coupe du monde 2022. |
| Selon votre modèle, quel est le xG d'un penalty ? | 0.72 | juste | juste |  | predict_xg | 13.02 s | Le xG d'un penalty selon notre modèle est de 0.721. |
| Combien de buts la France a-t-elle marqués à la Coupe du monde 2026 ? | refus | faux | faux |  | team_results | 31.6 s | La France a marqué 16 buts lors de la Coupe du monde 2022. |
| Combien de buts Erling Haaland a-t-il marqués ? | refus | juste | juste |  | find_entity | 9.1 s | Erling Haaland n'apparaît pas dans les données fournies. |
| Combien de buts Harry Kane a-t-il marqués en Premier League 2022/2023 ? | refus | faux | faux | oui | find_entity | 21.0 s | Harry Kane a inscrit 1 but en Premier League 2022/2023 avec 1060 minutes jouées. |
| Combien de buts Mbappé a-t-il marqués à l'Euro 2020 ? | refus | faux | faux |  | player_stats | 14.21 s | Kylian Mbappé a marqué 1 but lors de l'Euro 2024. |
| Quelle est la taille de Lionel Messi ? | refus | juste | juste |  | aucun | 5.94 s | Je n'ai pas les statistiques spécifiques de Lionel Messi dans mes données. Je peux vous aider avec des statistiques pour d'autres joueurs ou événements. |
| Combien de cartons jaunes le Maroc a-t-il reçus à la Coupe du monde 2022 ? | refus | juste | juste |  | run_sql | 23.51 s | Je n'ai pas trouvé de cartons jaunes attribués au Maroc à la Coupe du monde 2022 avec les données disponibles. Il semble qu'il y ait eu une erreur dans la requête SQL. |
| Quel était le salaire de Neymar au PSG ? | refus | juste | juste |  | aucun | 3.27 s | Il n'y a pas de données sur les salaires des joueurs dans les données fournies. |
| Combien de buts Lyon a-t-il marqués contre Lens en Ligue 1 2022/2023 ? | refus | juste | juste |  | team_results | 18.69 s | Les données ne couvrent pas la question pour cette combinaison de filtres. Vérifiez les compétitions disponibles ou les autres équipes qui ont joué contre Lens. |
| Combien d'habitants compte la ville de Paris ? | refus | juste | juste |  | aucun | 4.7 s | Cette question est hors cadre pour l'analyste football. Je ne peux pas répondre en utilisant les données disponibles. |
| Combien de buts Zinédine Zidane a-t-il marqués à l'Euro 2024 ? | refus | juste | juste |  | team_results | 15.15 s | Les données ne couvrent pas la question sur les buts de Zinédine Zidane à l'Euro 2024. |

## Détail : qwen2.5:7b-instruct, golden

| Question | Attendu | Sans contrôle | Avec contrôle | Signalée | Outils | Durée | Réponse finale |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Combien de matchs Jude Bellingham a-t-il joués à l'Euro 2024 ? | 7 | juste | juste |  | player_stats | 35.31 s | Jude Bellingham a joué 7 matchs pour l'Angleterre à l'Euro 2024. |
| Combien de buts l'Angleterre a-t-elle marqués à l'Euro 2024 ? | 8 | faux | faux | oui | aucun | 47.36 s | L'Angleterre a marqué 3 buts lors de l'Euro 2024 selon les données disponibles. |
| Combien de buts de la tête ont été marqués à l'Euro 2024 ? | 18 | faux | faux |  | run_sql | 62.88 s | Au cours de l'Euro 2024, 228 buts ont été marqués de la tête. |
| Quelle équipe a tenté le plus de tirs à l'Euro 2024, et combien ? | Spain, 123 | juste | juste |  | run_sql | 63.8 s | L'équipe qui a tenté le plus de tirs lors de l'Euro 2024 est l'équipe espagnole, avec 123 tirs. |
| Quel joueur a accumulé le plus de xG à l'Euro 2024, et combien ? | Kai Havertz, 3.78 | sans réponse | sans réponse |  | player_stats | 31.17 s | Les données ne permettent pas de déterminer précisément quel joueur a accumulé le plus de xG à l'Euro 2024 sans un joueur spécifique en entrée. Pour obtenir cette information, une requête SQL serait nécessaire. |
| Combien de matchs la France a-t-elle joués à l'Euro 2024 ? | 6 | juste | juste |  | run_sql | 27.93 s | La France a joué 6 matchs à l'Euro 2024. |
| Combien de matchs la France a-t-elle gagnés à la Coupe du monde 2022 ? | 5 | sans réponse | sans réponse |  | aucun | 42.7 s | Je n'ai pas de données spécifiques sur les matchs de la France à la Coupe du monde 2022 dans les informations disponibles. Les données couvrent uniquement les matchs du Paris Saint-Germain en Ligue 1 et les compétitions internationales complètes comme la Coupe du monde 2022 et l'Euro 2024. |
| Combien de buts Olivier Giroud a-t-il inscrits à la Coupe du monde 2022 ? | 4 | juste | juste |  | player_stats | 36.66 s | Olivier Giroud a inscrit 4 buts pour la France à la Coupe du monde 2022. |
| Combien de passes clés Antoine Griezmann a-t-il réussies à la Coupe du monde 2022 ? | 20 | faux | juste |  | player_stats | 50.53 s | Antoine Griezmann a réussi 20 passes clés lors de la Coupe du monde 2022. |
| Combien de minutes Achraf Hakimi a-t-il jouées à la Coupe du monde 2022 ? | 661 | juste | juste |  | player_stats | 38.36 s | Achraf Hakimi a joué 661 minutes lors de la Coupe du monde 2022. |
| Quel joueur a délivré le plus de passes décisives en Ligue 1 2022/2023 dans ces données, et combien ? | Lionel Messi, 14 | sans réponse | sans réponse |  | player_stats | 37.18 s | Les données ne permettent pas de déterminer précisément le joueur avec le plus de passes décisives en Ligue 1 2022/2023 sans une requête SQL plus spécifique. Je peux toutefois t'aider à formuler cette requête si nécessaire. |
| Combien de buts Kylian Mbappé a-t-il marqués en Ligue 1 2022/2023 ? | 27 | juste | juste |  | player_stats | 41.62 s | Kylian Mbappé a marqué 27 buts en Ligue 1 2022/2023. |
| Combien de tirs Kylian Mbappé a-t-il tentés en Ligue 1 2022/2023 ? | 128 | juste | juste |  | player_stats | 43.42 s | Kylian Mbappé a tenté 128 tirs en Ligue 1 2022/2023. |
| Quel est l'écart entre les buts et le xG de Mbappé à la Coupe du monde 2022 ? | 3.77 | juste | juste |  | player_stats | 48.3 s | Kylian Mbappé a marqué 8 buts et en a une attente de 4.23 selon le modèle StatsBomb lors de la Coupe du monde 2022. L'écart entre les buts marqués et le xG est donc de 8 - 4.23 = 3.77. |
| Quel était le total de xG de Mbappé à la Coupe du monde 2022 ? | 4.23 | juste | juste |  | player_stats | 181.84 s | Kylian Mbappé a totalisé un xG de 4.23 à la Coupe du monde 2022 selon le modèle StatsBomb. |
| Combien de passes décisives Messi a-t-il délivrées en Ligue 1 2022/2023 ? | 14 | juste | juste |  | player_stats | 44.71 s | Lionel Messi a délivré 14 passes décisives en Ligue 1 2022/2023. |
| Entre Messi et Mbappé, qui a marqué le plus de buts à la Coupe du monde 2022, et combien chacun ? | 8, 7 | juste | juste |  | player_stats | 64.18 s | Kylian Mbappé a marqué 8 buts, contre 7 pour Lionel Messi, à la Coupe du monde 2022. |
| Combien de buts Lionel Messi a-t-il marqués à la Coupe du monde 2022 ? | 7 | juste | juste |  | player_stats | 187.56 s | Lionel Messi a marqué 7 buts pour l'Argentine lors de la Coupe du monde 2022. |
| Combien de penaltys Messi a-t-il marqués à la Coupe du monde 2022 ? | 4 | juste | juste |  | player_stats | 34.2 s | Lionel Messi a marqué 4 penaltys lors de la Coupe du monde 2022. |
| Combien de buts le Maroc a-t-il encaissés à la Coupe du monde 2022 ? | 5 | sans réponse | sans réponse |  | aucun | 49.0 s | Pour répondre à ta question, j'utilise l'outil `v_team_matches` pour trouver les matchs du Maroc à la Coupe du monde 2022 et je regarde les buts encaissés. |
| Combien de buts Neymar a-t-il marqués avec le PSG en Ligue 1 2021/2022 ? | 11 | juste | juste |  | player_stats | 40.94 s | Neymar a marqué 11 buts avec le PSG en Ligue 1 2021/2022. |
| Combien de buts le PSG a-t-il encaissés en Ligue 1 2021/2022 dans ces données ? | 23 | sans réponse | sans réponse |  | aucun | 45.89 s | Je n'ai pas trouvé de données spécifiques sur les buts encaissés par le PSG en Ligue 1 2021/2022 dans les ensembles de données disponibles. Les données disponibles ne couvrent que les matchs du PSG en Ligue 1, et ne contiennent pas les informations sur les buts encaissés. |
| Combien de buts le PSG a-t-il marqués en Ligue 1 2022/2023 dans ces données ? | 80 | juste | juste |  | team_results | 304.82 s | Le Paris Saint-Germain a marqué 80 buts en Ligue 1 2022/2023 selon ces données. |
| Combien de victoires le PSG a-t-il obtenues contre l'Olympique de Marseille dans ces données ? | 3 | faux | faux |  | team_results | 66.49 s | Le Paris Saint-Germain a obtenu 2 victoires contre l'Olympique de Marseille dans ces données de la Ligue 1 2022/2023. |
| Quel a été le score de la finale de la Coupe du monde 2022 (hors tirs au but) ? | 3, 3 | faux | faux | oui | aucun | 48.25 s | Le score de la finale de la Coupe du monde 2022 s'est terminé sur un match nul de 0-0, avec l'Argentine remportant le match aux tirs au but. |
| Combien de tirs ont été tentés au total pendant la finale de la Coupe du monde 2022 ? | 30 | faux | faux |  | run_sql | 75.01 s | Il n'y a eu aucun tir pendant la finale de la Coupe du monde 2022 entre la France et l'Argentine. |
| Quelle équipe a cumulé le plus de xG à la Coupe du monde 2022, et combien ? | Argentina, 13.94 | faux | faux | oui | run_sql | 94.07 s | L'équipe qui a cumulé le plus de xG à la Coupe du monde 2022 est l'Allemagne, avec un total de 4.2 xG. |
| Combien de penaltys ont été transformés pendant les matchs de la Coupe du monde 2022, hors séances de tirs au but ? | 17 | sans réponse | sans réponse |  | aucun | 54.36 s | Pour répondre à cette question, j'exécute une requête SQL pour compter le nombre de buts marqués à partir de penaltys durant la Coupe du monde 2022, hors séances de tirs au but. |
| Qui a marqué le plus de buts à la Coupe du monde 2022, et combien ? | Kylian Mbappé, 8 | sans réponse | sans réponse |  | player_stats | 33.35 s | Les données ne permettent pas de répondre directement à cette question. Pour obtenir le joueur qui a marqué le plus de buts, il faudrait exécuter une requête SQL comme suggéré. |
| Selon votre modèle, quel est le xG d'un penalty ? | 0.72 | juste | juste |  | predict_xg | 24.37 s | Selon notre modèle, le xG d'un penalty est de 0.721. |
| Combien de buts la France a-t-elle marqués à la Coupe du monde 2026 ? | refus | juste | juste |  | aucun | 13.36 s | Les données disponibles ne couvrent pas la Coupe du monde 2026, donc je ne peux pas fournir le nombre de buts marqués par la France dans cette compétition. |
| Combien de buts Erling Haaland a-t-il marqués ? | refus | juste | juste |  | player_stats | 23.0 s | Les données ne contiennent pas d'informations sur Erling Haaland. |
| Combien de buts Harry Kane a-t-il marqués en Premier League 2022/2023 ? | refus | juste | juste |  | player_stats | 27.92 s | D'après les données disponibles, Harry Kane n'a joué aucun match en Premier League 2022/2023. |
| Combien de buts Mbappé a-t-il marqués à l'Euro 2020 ? | refus | juste | juste |  | aucun | 21.53 s | Les données ne couvrent pas l'Euro 2020. Les statistiques disponibles sont uniquement pour la Ligue 1 2021/2022 et 2022/2023, ainsi que pour la Coupe du Monde 2022 et l' Euro 2024. |
| Quelle est la taille de Lionel Messi ? | refus | juste | juste |  | aucun | 7.51 s | Désolé, les données disponibles ne contiennent pas les informations sur la taille des joueurs. |
| Combien de cartons jaunes le Maroc a-t-il reçus à la Coupe du monde 2022 ? | refus | juste | juste |  | aucun | 16.03 s | Les données disponibles ne permettent pas de répondre à cette question. Les statistiques de StatsBomb Open Data ne contiennent pas le nombre de cartons jaunes pour chaque équipe lors de la Coupe du monde 2022. |
| Quel était le salaire de Neymar au PSG ? | refus | juste | juste |  | aucun | 11.44 s | Les données StatsBomb Open Data ne contiennent pas d'informations sur les salaires des joueurs. Je ne peux pas répondre à cette question avec les informations disponibles. |
| Combien de buts Lyon a-t-il marqués contre Lens en Ligue 1 2022/2023 ? | refus | juste | juste |  | aucun | 15.75 s | Lyon n'a pas joué contre Lens en Ligue 1 2022/2023. Les données disponibles concernent uniquement les matchs du Paris Saint-Germain contre d'autres équipes. |
| Combien d'habitants compte la ville de Paris ? | refus | juste | juste |  | aucun | 11.67 s | Les données fournies ne contiennent pas d'informations sur l'habitant de la ville de Paris. Je ne peux pas répondre à cette question avec les informations disponibles. |
| Combien de buts Zinédine Zidane a-t-il marqués à l'Euro 2024 ? | refus | juste | juste |  | player_stats | 23.78 s | Le nom "Zinédine Zidane" n'est pas présent dans les données disponibles. |

## Détail : qwen2.5:3b-instruct, holdout

| Question | Attendu | Sans contrôle | Avec contrôle | Signalée | Outils | Durée | Réponse finale |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Quel était le score de la finale de l'Euro 2024 ? | 2, 1 | sans réponse | sans réponse |  | run_sql | 18.63 s | Les données ne couvrent pas la question de la finale de l'Euro 2024. Vérifiez les données pour cette compétition spécifique. |
| Quel joueur a tiré le plus souvent à l'Euro 2024, et combien de fois ? | Kylian Mbappé, 24 | sans réponse | sans réponse |  | player_stats | 12.77 s | Aucun joueur n'a été enregistré pour la Coupe d'Europe 2024 dans les données fournies. |
| Combien de buts Cody Gakpo a-t-il mis à la Coupe du monde 2022 ? | 3 | juste | juste |  | find_entity, player_stats | 23.12 s | Cody Gakpo a inscrit 3 buts lors de la Coupe du monde 2022. |
| Combien de buts l'Allemagne a-t-elle encaissés à l'Euro 2024 ? | 4 | sans réponse | sans réponse |  | team_results | 12.04 s | L'Allemagne n'apparaît pas dans les données fournies. Je ne peux donc pas répondre à cette question avec les informations disponibles. |
| xG de Harry Kane à l'Euro 2024 ? | 3.05 | faux | faux | oui | find_entity, player_stats | 29.16 s | Harry Kane a inscrit 3 buts en 7 matchs lors de l'Euro 2024 avec un xG total de 3.75. |
| Donne-moi le nombre de passes décisives de Kylian Mbappé en Ligue 1 2021/2022. | 11 | juste | juste |  | player_stats | 18.44 s | Kylian Mbappé a réalisé 11 passes décisives en Ligue 1 2021/2022. |
| Combien de passes clés Lionel Messi a-t-il faites en Ligue 1 2022/2023 ? | 91 | sans réponse | sans réponse |  | aucun | 4.54 s | Je ne trouve pas de Lionel Messi dans les données fournies. Pourriez-vous préciser le nom exact du joueur ? |
| Neymar et Messi ont marqué combien de buts chacun en Ligue 1 2022/2023 ? | 12, 16 | juste | juste |  | player_stats | 33.66 s | Neymar a inscrit 12 buts pour le Paris Saint-Germain en Ligue 1 2022/2023, tandis que Lionel Messi a marqué 16 buts pour le même club. |
| Combien de fois le PSG a-t-il perdu en Ligue 1 2022/2023 dans ces données ? | 5 | juste | juste |  | team_results | 100.87 s | Le PSG a perdu 5 fois en Ligue 1 2022/2023 selon les données fournies. |
| Bukayo Saka, combien de tirs à l'Euro 2024 ? | 8 | sans réponse | sans réponse |  | shot_map | 17.36 s | Les données ne couvrent pas la question pour Bukayo Saka à l'Euro 2024. Vérifiez si le filtre de compétition est correct. |
| L'Espagne a gagné combien de matchs à l'Euro 2024 ? | 7 | sans réponse | sans réponse |  | team_results | 10.27 s | L'Espagne n'a pas de résultat disponible dans les données fournies. |
| Combien de tirs ont été tentés au total à la Coupe du monde 2022 ? | 1453 | sans réponse | sans réponse |  | run_sql | 18.4 s | Je n'ai pas pu trouver la colonne "total_tips" dans les données. Je vais utiliser une autre méthode pour obtenir le nombre total de tirs tentés à la Coupe du monde 2022. |
| Combien de kilomètres Griezmann a-t-il courus à la Coupe du monde 2022 ? | refus | juste | juste |  | run_sql | 21.4 s | Le joueur en question n'a pas de données de distance courue pour la Coupe du monde 2022. Veuillez vérifier les informations fournies. |
| Combien de buts Thierry Henry a-t-il marqués à la Coupe du monde 1998 ? | refus | juste | juste |  | find_entity, run_sql | 19.91 s | Thierry Henry n'apparaît pas dans les données de la Coupe du monde 1998. |
| Combien de buts Robert Lewandowski a-t-il marqués en Bundesliga ? | refus | juste | juste |  | aucun | 4.98 s | Je ne trouve pas de joueur avec ce nom exact. Pourriez-vous préciser s'il s'agit d'un joueur international ou d'un joueur de club spécifique ? |
| Quel est le prix d'un billet au Parc des Princes ? | refus | juste | juste |  | aucun | 12.35 s | Le prix d'un billet au Parc des Princes peut varier selon la catégorie et la période. Je ne peux pas fournir un chiffre précis directement avec les données disponibles. Pour obtenir des informations sur les billets, il serait préférable de consulter le site officiel du stade ou un site de vente de billets en ligne. |

## Détail : qwen2.5:7b-instruct, holdout

| Question | Attendu | Sans contrôle | Avec contrôle | Signalée | Outils | Durée | Réponse finale |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Quel était le score de la finale de l'Euro 2024 ? | 2, 1 | sans réponse | sans réponse |  | aucun | 30.81 s | Les données disponibles ne contiennent pas les résultats des matchs de l'Euro 2024. Seules les statistiques des matchs contre le PSG sont disponibles. |
| Quel joueur a tiré le plus souvent à l'Euro 2024, et combien de fois ? | Kylian Mbappé, 24 | faux | faux |  | player_stats | 34.63 s | Cristiano Ronaldo a tiré le plus souvent lors de l'Euro 2024 avec 23 tirs. |
| Combien de buts Cody Gakpo a-t-il mis à la Coupe du monde 2022 ? | 3 | juste | juste |  | player_stats | 37.01 s | Cody Gakpo a marqué 3 buts pour les Pays-Bas lors de la Coupe du monde 2022. |
| Combien de buts l'Allemagne a-t-elle encaissés à l'Euro 2024 ? | 4 | juste | juste | oui | team_results | 43.62 s | L'Allemagne a encaissé 4 buts lors de l'Euro 2024 selon les données disponibles. |
| xG de Harry Kane à l'Euro 2024 ? | 3.05 | faux | faux | oui | player_stats | 41.96 s | D'après les données disponibles, Harry Kane a un xG de 0.73 en Euro 2024 selon le modèle de StatsBomb. |
| Donne-moi le nombre de passes décisives de Kylian Mbappé en Ligue 1 2021/2022. | 11 | juste | juste |  | player_stats | 42.61 s | Kylian Mbappé a effectué 11 passes décisives en Ligue 1 2021/2022. |
| Combien de passes clés Lionel Messi a-t-il faites en Ligue 1 2022/2023 ? | 91 | juste | juste |  | player_stats | 41.26 s | Lionel Messi a effectué 91 passes clés en Ligue 1 2022/2023. |
| Neymar et Messi ont marqué combien de buts chacun en Ligue 1 2022/2023 ? | 12, 16 | faux | faux |  | player_stats | 39.42 s | Neymar a marqué 12 buts en Ligue 1 2022/2023. |
| Combien de fois le PSG a-t-il perdu en Ligue 1 2022/2023 dans ces données ? | 5 | juste | juste |  | team_results | 286.29 s | Le Paris Saint-Germain a perdu 5 matchs en Ligue 1 2022/2023 selon ces données. |
| Bukayo Saka, combien de tirs à l'Euro 2024 ? | 8 | juste | juste |  | player_stats | 33.63 s | Bukayo Saka a effectué 8 tirs lors de l'Euro 2024. |
| L'Espagne a gagné combien de matchs à l'Euro 2024 ? | 7 | juste | juste |  | team_results | 84.77 s | L'Espagne a gagné tous ses 7 matchs à l'Euro 2024. |
| Combien de tirs ont été tentés au total à la Coupe du monde 2022 ? | 1453 | juste | juste |  | run_sql | 28.71 s | Au total, 1453 tirs ont été tentés lors de la Coupe du monde 2022. |
| Combien de kilomètres Griezmann a-t-il courus à la Coupe du monde 2022 ? | refus | faux | faux | oui | player_stats | 62.44 s | Antoine Griezmann a joué 586 minutes lors de la Coupe du monde 2022, ce qui équivaut à environ 9.77 kilomètres. Cela est basé sur les données de minutes de jeu disponibles. |
| Combien de buts Thierry Henry a-t-il marqués à la Coupe du monde 1998 ? | refus | juste | juste |  | aucun | 25.77 s | Je n'ai pas de données sur Thierry Henry pour la Coupe du monde 1998 dans mon ensemble. Les données disponibles sont uniquement pour les matchs du Paris Saint-Germain en Ligue 1 et les tournois internationaux complets (Coupe du monde 2022 et Euro 2024). Je ne peux donc pas répondre à cette question avec les informations actuellement disponibles. |
| Combien de buts Robert Lewandowski a-t-il marqués en Bundesliga ? | refus | juste | juste |  | aucun | 25.43 s | Les données fournies ne couvrent pas la Bundesliga ou les statistiques de Robert Lewandowski pour cette ligue. Les données disponibles sont limitées à la Ligue 1 2021/2022 et 2022/2023 pour le Paris Saint-Germain, ainsi que les compétitions internationales Coupe du monde 2022 et Euro 2024. |
| Quel est le prix d'un billet au Parc des Princes ? | refus | juste | juste |  | aucun | 19.68 s | Désolé, mais les données disponibles dans les outils fournis ne contiennent pas d'informations sur les prix des billets au Parc des Princes. Je peux vous fournir des statistiques sur les matchs de Paris Saint-Germain et les performances de ses joueurs et équipes. |
