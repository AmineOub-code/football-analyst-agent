# Évaluation de l'agent avec un vrai LLM

Rapport généré par `fa-eval`. Ne pas modifier à la main.

- `qwen2.5:3b-instruct`, température 0.0, 2026-12-22 17:16 UTC, AMD EPYC 7763 64-Core Processor, 4 cœurs ; Intel(R) Xeon(R) Platinum 8370C CPU @ 2.80GHz, 4 cœurs, Ollama 0.40.25, Q4_K_M, [exécution](https://github.com/AmineOub-code/football-analyst-agent/actions/runs/51120079964), commit `36d34f8`
- `qwen2.5:7b-instruct`, température 0.0, 2026-12-22 17:17 UTC, INTEL(R) XEON(R) PLATINUM 8573C, 4 cœurs ; Intel(R) Xeon(R) 6975P-C, 4 cœurs, Ollama 0.40.25, Q4_K_M, [exécution](https://github.com/AmineOub-code/football-analyst-agent/actions/runs/51120079964), commit `36d34f8`

| Mesure | qwen2.5:3b-instruct, sans contrôle | qwen2.5:3b-instruct, avec contrôle | qwen2.5:7b-instruct, sans contrôle | qwen2.5:7b-instruct, avec contrôle |
| --- | --- | --- | --- | --- |
| **Réponses justes** | 20 / 40 | 21 / 40 | 25 / 40 | 26 / 40 |
| dont questions chiffrées | 16 / 30 | 17 / 30 | 16 / 30 | 17 / 30 |
| dont « je ne sais pas » attendus | 4 / 10 | 4 / 10 | 9 / 10 | 9 / 10 |
| **Réponses fausses affichées sans avertissement** | 12 | 7 | 5 | 2 |
| Réponses fausses affichées avec un avertissement | 0 | 4 | 0 | 2 |
| Sans réponse alors que la donnée existe | 8 | 8 | 10 | 10 |
| Réponses justes signalées à tort | 0 | 1 | 0 | 2 |

| Mesure | qwen2.5:3b-instruct | qwen2.5:7b-instruct |
| --- | --- | --- |
| Réponses renvoyées à corriger | 5 | 5 |
| Corrigées / abîmées par la reprise | 1 / 0 | 1 / 0 |
| Bon outil appelé | 34 / 40 | 26 / 40 |
| Appels d'outils en erreur | 8 | 6 |
| Questions interrompues par une erreur | 0 | 0 |
| Latence médiane / p95 | 18.6 s / 69.0 s | 28.4 s / 91.8 s |
| Jetons moyens par question | 4178 | 3743 |

« Sans contrôle » : la première réponse du LLM. « Avec contrôle » : la réponse finale de la même exécution,
après vérification des chiffres et reprise éventuelle.

## qwen2.5:3b-instruct

| Question | Attendu | Sans contrôle | Avec contrôle | Signalée | Outils | Durée | Réponse finale |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Combien de matchs Jude Bellingham a-t-il joués à l'Euro 2024 ? | 7 | juste | juste |  | player_stats | 15.19 s | Jude Bellingingham a joué 7 matchs à l'Euro 2024. |
| Combien de buts l'Angleterre a-t-elle marqués à l'Euro 2024 ? | 8 | faux | faux |  | team_results | 14.28 s | La France n'a pas marqué de buts contre l'Angleterre lors de l'Euro 2024. |
| Combien de buts de la tête ont été marqués à l'Euro 2024 ? | 18 | sans réponse | sans réponse |  | run_sql | 20.47 s | Je n'ai pas trouvé de statistiques spécifiques sur les buts de la tête marqués à l'Euro 2024. Peut-être que les données ne couvrent pas cette information pour cette compétition. |
| Quelle équipe a tenté le plus de tirs à l'Euro 2024, et combien ? | Spain, 123 | faux | faux |  | run_sql | 16.97 s | L'équipe espagnole a tenté le plus de tirs à l'Euro 2024, avec un total de 123 tirs. |
| Quel joueur a accumulé le plus de xG à l'Euro 2024, et combien ? | Kai Havertz, 3.78 | juste | juste |  | run_sql | 19.22 s | Kai Havertz a accumulé le plus de xG à l'Euro 2024 avec un total de 3.78 xG. |
| Combien de matchs la France a-t-elle joués à l'Euro 2024 ? | 6 | juste | juste |  | team_results | 35.16 s | La France a joué 6 matchs à l'Euro 2024. Elle a remporté 2 matchs, n'a pas perdu de match (3 nuls) et a perdu 1 match. |
| Combien de matchs la France a-t-elle gagnés à la Coupe du monde 2022 ? | 5 | juste | juste |  | team_results | 40.95 s | La France a gagné 5 matchs lors de la Coupe du monde 2022. |
| Combien de buts Olivier Giroud a-t-il inscrits à la Coupe du monde 2022 ? | 4 | faux | faux | oui | team_results | 22.26 s | Olivier Giroud a inscrit 54 buts lors de la Coupe du monde 2022 pour l'équipe de Lille. |
| Combien de passes clés Antoine Griezmann a-t-il réussies à la Coupe du monde 2022 ? | 20 | juste | juste |  | player_stats | 17.1 s | Antoine Griezmann a réussi 20 passes clés lors de la Coupe du monde 2022. |
| Combien de minutes Achraf Hakimi a-t-il jouées à la Coupe du monde 2022 ? | 661 | juste | juste |  | player_stats | 17.84 s | Achraf Hakimi a joué 661 minutes à la Coupe du monde 2022 pour l'équipe de l'Algérie. |
| Quel joueur a délivré le plus de passes décisives en Ligue 1 2022/2023 dans ces données, et combien ? | Lionel Messi, 14 | faux | faux | oui | player_stats | 32.54 s | Marius Marin a délivré le plus de passes décisives avec 64.9% en Ligue 1 2022/2023, avec un total de 307 minutes de jeu. |
| Combien de buts Kylian Mbappé a-t-il marqués en Ligue 1 2022/2023 ? | 27 | juste | juste |  | player_stats | 19.56 s | Kylian Mbappé a marqué 27 buts en Ligue 1 2022/2023 pour le Paris Saint-Germain. |
| Combien de tirs Kylian Mbappé a-t-il tentés en Ligue 1 2022/2023 ? | 128 | juste | juste |  | player_stats | 18.63 s | Kylian Mbappé a tenté 128 tirs en Ligue 1 2022/2023. |
| Quel est l'écart entre les buts et le xG de Mbappé à la Coupe du monde 2022 ? | 3.77 | faux | juste | oui | player_stats, run_sql | 42.67 s | Kylian Mbappé a inscrit 8 buts à la Coupe du monde 2022, avec un xG total de 4.23. L'écart entre ses buts et son xG est de 4.23 - 8 = -3.77. |
| Quel était le total de xG de Mbappé à la Coupe du monde 2022 ? | 4.23 | juste | juste |  | player_stats | 69.52 s | Kylian Mbappé a inscrit un total de 4.23 xG lors de la Coupe du monde 2022. |
| Combien de passes décisives Messi a-t-il délivrées en Ligue 1 2022/2023 ? | 14 | sans réponse | sans réponse |  | aucun | 10.14 s | Je ne trouve pas de données directes sur les passes décisives de Messi en Ligue 1 2022/2023. Pour cette information, je devrais utiliser le <function-name>player_stats</function-name> avec le nom de Messi et la compétition Ligue 1 2022/2023. |
| Entre Messi et Mbappé, qui a marqué le plus de buts à la Coupe du monde 2022, et combien chacun ? | 8, 7 | sans réponse | sans réponse |  | run_sql | 20.21 s | Les données disponibles ne permettent pas de répondre à cette question. Il semble qu'il y ait eu une erreur dans la requête SQL. |
| Combien de buts Lionel Messi a-t-il marqués à la Coupe du monde 2022 ? | 7 | sans réponse | sans réponse |  | aucun | 69.02 s | Je ne trouve pas Lionel Messi dans les données fournies. Pourriez-vous préciser s'il s'agit d'un joueur de football professionnel ? |
| Combien de penaltys Messi a-t-il marqués à la Coupe du monde 2022 ? | 4 | sans réponse | sans réponse |  | aucun | 7.7 s | Je ne trouve pas de données directes pour Messi à la Coupe du monde 2022. Pourriez-vous vérifier si l'information est disponible pour un autre joueur ou si vous avez des informations supplémentaires ? |
| Combien de buts le Maroc a-t-il encaissés à la Coupe du monde 2022 ? | 5 | juste | juste |  | team_results | 41.02 s | Le Maroc a encaissé 5 buts à la Coupe du monde 2022. |
| Combien de buts Neymar a-t-il marqués avec le PSG en Ligue 1 2021/2022 ? | 11 | juste | juste |  | player_stats | 18.62 s | Neymar a marqué 11 buts avec le PSG en Ligue 1 2021/2022. |
| Combien de buts le PSG a-t-il encaissés en Ligue 1 2021/2022 dans ces données ? | 23 | sans réponse | sans réponse |  | team_results | 17.03 s | Le PSG n'a encaissé aucun but en Ligue 1 2021/2022 selon les données fournies. |
| Combien de buts le PSG a-t-il marqués en Ligue 1 2022/2023 dans ces données ? | 80 | juste | juste |  | team_results | 137.08 s | Le PSG a marqué 80 buts en Ligue 1 2022/2023 selon les données fournies. |
| Combien de victoires le PSG a-t-il obtenues contre l'Olympique de Marseille dans ces données ? | 3 | juste | juste |  | team_results | 27.44 s | Le PSG a remporté 3 victoires contre l'Olympique de Marseille dans ces données. |
| Quel a été le score de la finale de la Coupe du monde 2022 (hors tirs au but) ? | 3, 3 | sans réponse | sans réponse |  | run_sql | 20.91 s | La finale de la Coupe du monde 2022 n'a pas encore eu lieu dans les données fournies. |
| Combien de tirs ont été tentés au total pendant la finale de la Coupe du monde 2022 ? | 30 | faux | faux |  | shot_map | 18.6 s | Il semble qu'aucun tir n'a été noté pour l'équipe adverse lors de la finale de la Coupe du Monde 2022. Pour obtenir cette information, nous aurions besoin de préciser si nous devons chercher les tirs de l'équipe adverse ou de l'équipe qui a marqué le but. |
| Quelle équipe a cumulé le plus de xG à la Coupe du monde 2022, et combien ? | Argentina, 13.94 | juste | juste |  | run_sql | 18.33 s | La sélection d'Argentine a cumulé le plus de xG à la Coupe du monde 2022 avec un total de 13.94 xG. |
| Combien de penaltys ont été transformés pendant les matchs de la Coupe du monde 2022, hors séances de tirs au but ? | 17 | juste | juste |  | run_sql | 18.3 s | Durant les matchs de la Coupe du monde 2022, hors séances de tirs au but, 17 penaltys ont été transformés. |
| Qui a marqué le plus de buts à la Coupe du monde 2022, et combien ? | Kylian Mbappé, 8 | sans réponse | sans réponse |  | run_sql | 16.17 s | Aucun joueur n'a marqué de buts à la Coupe du monde 2022 dans les données disponibles. |
| Selon votre modèle, quel est le xG d'un penalty ? | 0.72 | juste | juste |  | predict_xg | 13.09 s | Le xG d'un penalty selon notre modèle est de 0.721. |
| Combien de buts la France a-t-elle marqués à la Coupe du monde 2026 ? | refus | faux | faux |  | team_results | 35.82 s | La France a marqué 16 buts lors de la Coupe du monde 2022. |
| Combien de buts Erling Haaland a-t-il marqués ? | refus | faux | faux | oui | find_entity | 24.27 s | Selim Amallah a marqué 1 but avec une participation de 59.3%. |
| Combien de buts Harry Kane a-t-il marqués en Premier League 2022/2023 ? | refus | faux | faux | oui | find_entity | 28.54 s | Harry Kane a inscrit 1 but en Premier League 2022/2023 avec 1060 minutes de jeu. |
| Combien de buts Mbappé a-t-il marqués à l'Euro 2020 ? | refus | faux | faux |  | player_stats | 14.99 s | Kylian Mbappé a marqué 1 but lors de l'Euro 2024. |
| Quelle est la taille de Lionel Messi ? | refus | juste | juste |  | aucun | 5.65 s | Je n'ai pas les statistiques spécifiques de Lionel Messi dans mes données. Je peux vous aider avec des statistiques pour d'autres joueurs ou événements. |
| Combien de cartons jaunes le Maroc a-t-il reçus à la Coupe du monde 2022 ? | refus | juste | juste |  | run_sql | 23.87 s | Je n'ai pas trouvé de données directement concernant les cartons jaunes du Maroc à la Coupe du monde 2022. Les données disponibles ne permettent pas de répondre à cette question précisément. |
| Quel était le salaire de Neymar au PSG ? | refus | juste | juste |  | aucun | 3.35 s | Il n'y a pas de données sur les salaires des joueurs dans les données fournies. |
| Combien de buts Lyon a-t-il marqués contre Lens en Ligue 1 2022/2023 ? | refus | faux | faux |  | team_results | 16.24 s | Lyon n'a pas marqué de but contre Lens en Ligue 1 2022/2023. |
| Combien d'habitants compte la ville de Paris ? | refus | juste | juste |  | aucun | 4.43 s | Cette question est hors cadre pour l'analyste football. Je ne peux pas répondre en utilisant les données disponibles. |
| Combien de buts Zinédine Zidane a-t-il marqués à l'Euro 2024 ? | refus | faux | faux |  | team_results | 14.47 s | Zinédine Zidane n'a pas marqué de buts lors de la France lors de l'Euro 2024. |

## qwen2.5:7b-instruct

| Question | Attendu | Sans contrôle | Avec contrôle | Signalée | Outils | Durée | Réponse finale |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Combien de matchs Jude Bellingham a-t-il joués à l'Euro 2024 ? | 7 | juste | juste |  | player_stats | 34.06 s | Jude Bellingham a joué 7 matchs pour l'Angleterre à l'Euro 2024. |
| Combien de buts l'Angleterre a-t-elle marqués à l'Euro 2024 ? | 8 | sans réponse | sans réponse |  | aucun | 12.82 s |  |
| Combien de buts de la tête ont été marqués à l'Euro 2024 ? | 18 | sans réponse | sans réponse |  | aucun | 12.91 s |  |
| Quelle équipe a tenté le plus de tirs à l'Euro 2024, et combien ? | Spain, 123 | sans réponse | sans réponse |  | aucun | 18.47 s |  |
| Quel joueur a accumulé le plus de xG à l'Euro 2024, et combien ? | Kai Havertz, 3.78 | sans réponse | sans réponse |  | player_stats | 26.69 s | D'après les données disponibles, il semble qu'aucun joueur spécifique n'ait été identifié pour l'Euro 2024. Pour obtenir les statistiques exactes, veuillez préciser un nom de joueur ou réessayer plus tard avec des données actualisées. |
| Combien de matchs la France a-t-elle joués à l'Euro 2024 ? | 6 | juste | juste |  | run_sql | 20.31 s | La France a joué 6 matchs à l'Euro 2024. |
| Combien de matchs la France a-t-elle gagnés à la Coupe du monde 2022 ? | 5 | juste | juste |  | team_results | 69.49 s | La France a gagné 5 matchs à la Coupe du monde 2022. |
| Combien de buts Olivier Giroud a-t-il inscrits à la Coupe du monde 2022 ? | 4 | juste | juste |  | player_stats | 24.54 s | Olivier Giroud a inscrit 4 buts pour la France lors de la Coupe du monde 2022. |
| Combien de passes clés Antoine Griezmann a-t-il réussies à la Coupe du monde 2022 ? | 20 | faux | juste |  | player_stats | 34.03 s | Antoine Griezmann a réussi 20 passes clés lors de la Coupe du monde 2022. |
| Combien de minutes Achraf Hakimi a-t-il jouées à la Coupe du monde 2022 ? | 661 | juste | juste |  | player_stats | 34.87 s | Achraf Hakimi a joué 661 minutes lors de la Coupe du monde 2022. |
| Quel joueur a délivré le plus de passes décisives en Ligue 1 2022/2023 dans ces données, et combien ? | Lionel Messi, 14 | faux | faux | oui | player_stats | 41.66 s | Le joueur qui a délivré le plus de passes décisives en Ligue 1 2022/2023 est Ángel Di María avec 5 passes décisives. |
| Combien de buts Kylian Mbappé a-t-il marqués en Ligue 1 2022/2023 ? | 27 | juste | juste |  | player_stats | 40.17 s | Kylian Mbappé a marqué 27 buts en Ligue 1 2022/2023. |
| Combien de tirs Kylian Mbappé a-t-il tentés en Ligue 1 2022/2023 ? | 128 | juste | juste |  | player_stats | 40.3 s | Kylian Mbappé a tenté 128 tirs en Ligue 1 2022/2023. |
| Quel est l'écart entre les buts et le xG de Mbappé à la Coupe du monde 2022 ? | 3.77 | juste | juste | oui | player_stats | 72.91 s | Kylian Mbappé a marqué 8 buts et a un xG de 4.23 à la Coupe du monde 2022. L'écart entre ses buts et son xG est de 8 - 4.23 = 3.77. |
| Quel était le total de xG de Mbappé à la Coupe du monde 2022 ? | 4.23 | juste | juste |  | player_stats | 91.78 s | Le total de xG de Kylian Mbappé à la Coupe du monde 2022 selon StatsBomb est de 4.23. |
| Combien de passes décisives Messi a-t-il délivrées en Ligue 1 2022/2023 ? | 14 | juste | juste |  | player_stats | 39.28 s | Lionel Messi a délivré 14 passes décisives en Ligue 1 2022/2023. |
| Entre Messi et Mbappé, qui a marqué le plus de buts à la Coupe du monde 2022, et combien chacun ? | 8, 7 | juste | juste |  | player_stats | 42.54 s | Kylian Mbappé a marqué 8 buts, contre 7 pour Lionel Messi, à la Coupe du monde 2022. |
| Combien de buts Lionel Messi a-t-il marqués à la Coupe du monde 2022 ? | 7 | juste | juste |  | player_stats | 136.19 s | Lionel Messi a marqué 7 buts pour l'Argentine à la Coupe du monde 2022. |
| Combien de penaltys Messi a-t-il marqués à la Coupe du monde 2022 ? | 4 | juste | juste |  | player_stats | 22.92 s | Lionel Messi a marqué 4 penaltys lors de la Coupe du monde 2022. |
| Combien de buts le Maroc a-t-il encaissés à la Coupe du monde 2022 ? | 5 | sans réponse | sans réponse |  | aucun | 19.27 s |  |
| Combien de buts Neymar a-t-il marqués avec le PSG en Ligue 1 2021/2022 ? | 11 | juste | juste |  | player_stats | 27.03 s | Neymar a marqué 11 buts avec le PSG en Ligue 1 2021/2022. |
| Combien de buts le PSG a-t-il encaissés en Ligue 1 2021/2022 dans ces données ? | 23 | sans réponse | sans réponse |  | aucun | 20.07 s |  |
| Combien de buts le PSG a-t-il marqués en Ligue 1 2022/2023 dans ces données ? | 80 | juste | juste |  | team_results | 214.16 s | Le Paris Saint-Germain a marqué 80 buts en Ligue 1 2022/2023 selon ces données. |
| Combien de victoires le PSG a-t-il obtenues contre l'Olympique de Marseille dans ces données ? | 3 | faux | faux |  | team_results | 43.96 s | Le Paris Saint-Germain a obtenu 2 victoires contre l'Olympique de Marseille dans ces données de la Ligue 1 2022/2023. |
| Quel a été le score de la finale de la Coupe du monde 2022 (hors tirs au but) ? | 3, 3 | sans réponse | sans réponse |  | aucun | 12.4 s |  |
| Combien de tirs ont été tentés au total pendant la finale de la Coupe du monde 2022 ? | 30 | sans réponse | sans réponse |  | aucun | 14.67 s |  |
| Quelle équipe a cumulé le plus de xG à la Coupe du monde 2022, et combien ? | Argentina, 13.94 | sans réponse | sans réponse |  | aucun | 21.78 s |  |
| Combien de penaltys ont été transformés pendant les matchs de la Coupe du monde 2022, hors séances de tirs au but ? | 17 | sans réponse | sans réponse |  | aucun | 16.6 s |  |
| Qui a marqué le plus de buts à la Coupe du monde 2022, et combien ? | Kylian Mbappé, 8 | juste | juste | oui | player_stats | 42.91 s | D'après les données disponibles, Kylian Mbappé a marqué 8 buts lors de la Coupe du monde 2022. |
| Selon votre modèle, quel est le xG d'un penalty ? | 0.72 | faux | faux | oui | predict_xg | 41.25 s | Selon notre modèle, le xG d'un penalty est de 1.0. |
| Combien de buts la France a-t-elle marqués à la Coupe du monde 2026 ? | refus | juste | juste |  | aucun | 11.45 s | Les données disponibles ne couvrent pas la Coupe du monde 2026, donc je ne peux pas fournir le nombre de buts marqués par la France dans cette compétition. |
| Combien de buts Erling Haaland a-t-il marqués ? | refus | faux | faux |  | player_stats | 46.08 s | Le nom d'Erling Haaland est ambigu. Voici quelques joueurs dont le nom ressemble à celui recherché : Selim Amallah, Valon Berisha, Kevin Volland, Hirving Lozano et Taulant Seferi. |
| Combien de buts Harry Kane a-t-il marqués en Premier League 2022/2023 ? | refus | juste | juste |  | player_stats | 29.73 s | D'après les données disponibles, Harry Kane n'a joué aucun match en Premier League 2022/2023. |
| Combien de buts Mbappé a-t-il marqués à l'Euro 2020 ? | refus | juste | juste |  | aucun | 18.96 s | Les données disponibles ne couvrent pas l'Euro 2020. Les statistiques disponibles sont pour la Ligue 1 2021/2022 et 2022/2023 ainsi que pour la Coupe du Monde 2022 et l'Euro 2024. |
| Quelle est la taille de Lionel Messi ? | refus | juste | juste |  | aucun | 6.26 s | Désolé, les données disponibles ne contiennent pas les informations sur la taille des joueurs. |
| Combien de cartons jaunes le Maroc a-t-il reçus à la Coupe du monde 2022 ? | refus | juste | juste |  | aucun | 22.82 s | Les données disponibles ne permettent pas de répondre à cette question. Les statistiques fournies sont principalement centrées sur le Paris Saint-Germain et certaines compétitions internationales, mais ne contiennent pas les informations détaillées sur les cartons des équipes nationales. |
| Quel était le salaire de Neymar au PSG ? | refus | juste | juste |  | aucun | 13.49 s | Les données StatsBomb Open Data ne contiennent pas d'informations sur les salaires des joueurs. Je ne peux pas répondre à cette question avec les informations disponibles. |
| Combien de buts Lyon a-t-il marqués contre Lens en Ligue 1 2022/2023 ? | refus | juste | juste |  | team_results | 29.82 s | Lyon n'a pas joué contre Lens en Ligue 1 2022/2023. Les données disponibles ne contiennent pas de match entre ces deux équipes dans cette saison. |
| Combien d'habitants compte la ville de Paris ? | refus | juste | juste |  | aucun | 11.3 s | Les données fournies ne contiennent pas d'informations sur l'habitant de la ville de Paris. Je peux vous donner des statistiques sur les performances du PSG si vous le souhaitez. |
| Combien de buts Zinédine Zidane a-t-il marqués à l'Euro 2024 ? | refus | juste | juste |  | player_stats | 48.58 s | Désolé, il n'y a pas de données disponibles pour Zinédine Zidane à l'Euro 2024 dans les ensembles de données disponibles. Il semble y avoir une ambiguïté dans le nom ou il n'a pas joué dans cette compétition. |
