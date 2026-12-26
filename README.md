# Football Analyst Agent

**Le problème.** Un assistant IA branché sur les données d'une entreprise peut inventer un chiffre, ou donner le bon
chiffre à la mauvaise question. Celui qui le croit prend une mauvaise décision. Ce dépôt montre comment repérer ces
chiffres, et mesure ce qui passe encore. Les données sont du football parce qu'elles sont publiques et que chacun peut
vérifier.

**Ce qui se transpose** : le même contrôle s'applique à un assistant sur des ventes, des mesures de qualité ou un
historique de maintenance ; il faut changer les outils et la liste des champs, pas le principe.

**Comment.** Un agent LangGraph répond en français à partir d'une base DuckDB. Après chaque réponse, un nœud compare
chaque nombre aux résultats des outils. Un nombre sans source renvoie le LLM corriger ; s'il persiste, la réponse est
affichée avec un avertissement.

## Résultats avec un vrai LLM

56 questions, deux modèles ouverts, sur une machine GitHub Actions sans carte graphique (22/12/2026,
[exécution](https://github.com/AmineOub-code/football-analyst-agent/actions/runs/51125741249), Ollama 0.40.25, Q4_K_M,
température 0). « Sans contrôle » est la première réponse du LLM, « avec » la réponse finale de la même exécution.

| 40 questions de référence | qwen2.5 3b, sans → avec contrôle | qwen2.5 7b, sans → avec contrôle |
| --- | --- | --- |
| Réponses justes | 25 → 25 | 26 → 27 |
| Fausses, affichées **sans avertissement** | 5 → **2** | 7 → **3** |
| Fausses, affichées avec un avertissement | 0 → 3 | 0 → 3 |
| Sans réponse alors que la donnée existe | 10 → 10 | 7 → 7 |
| « Je ne sais pas » quand il le faut (compté dans les justes) | 7 / 10 | 10 / 10 |
| Durée médiane / p95 | 19 s / 74 s | 41 s / 182 s |

| 16 questions réservées, jamais utilisées pour corriger l'agent | qwen2.5 3b | qwen2.5 7b |
| --- | --- | --- |
| Réponses justes | 8 → 8 | 11 → 11 |
| Fausses, affichées **sans avertissement** | 1 → **0** | 4 → **2** |

**Ce que ces chiffres disent.** Ces petits modèles se trompent souvent : une question chiffrée sur trois à deux sur
trois reste sans bonne réponse. Le contrôle ne rend presque pas l'agent plus juste (70 puis 71 réponses justes sur 112).
Il sert à ne pas croire une réponse fausse : 17 passaient sans avertissement, il en reste 7. Ces 7-là ont un point
commun : le nombre vient bien des données, mais il ne répond pas à la question, ou pas entièrement. Petits effectifs : ce sont des ordres de
grandeur, pas une comparaison fine des deux modèles.

Toutes les réponses : [reports/agent_eval.md](reports/agent_eval.md). Le détail de la méthode est
[plus bas](#évaluation-de-lagent).

![Démo : rejeu d'une exécution réelle](docs/demo.png)

**Voir sans rien installer** : la [démo en ligne](https://ao-qbykf8letw.vercel.app/#fa-replay) ([explications](#démo--rejeu-dexécutions-réelles)) rejoue ces exécutions étape par étape,
échecs compris. C'est un rejeu : elle ne contient pas de modèle et ne répond pas à de nouvelles questions.

**Données** : 173 matchs StatsBomb Open Data, soit 653 817 événements et 4 366 tirs : les matchs du PSG en
Ligue 1 2021/22 et 2022/23 (l'ère Messi, Mbappé, Neymar), la Coupe du monde 2022 et l'Euro 2024.

## Ce que montre le projet

| Brique | Contenu |
| --- | --- |
| Ingénierie des données | Ingestion asynchrone, modèle analytique DuckDB (5 tables, 3 vues), contrôles qualité : le score de chaque match est reconstruit à partir des événements |
| Machine learning | Modèle xG (probabilité qu'un tir devienne un but) : géométrie du tir et positions des défenseurs (freeze frames), validation croisée groupée par match, test sur une compétition jamais vue, calibration, suivi MLflow |
| Agent LLM | LangGraph : agent ⇄ 6 outils (stats, résultats, carte des tirs, xG, SQL, recherche de noms), puis un nœud de vérification des chiffres |
| Sécurité | SQL généré par le LLM analysé par `sqlglot` : SELECT uniquement, liste blanche de vues, `LIMIT` forcé, délai maximal, base en lecture seule sans accès externe |
| Interopérabilité | Serveur **MCP** : les mêmes outils sont utilisables depuis Claude Desktop, un IDE ou un autre agent |
| Back-end | FastAPI, streaming SSE des étapes de l'agent, métriques **Prometheus** (latence, tokens, outils, taux de vérification), logs JSON |
| Front-end | React + TypeScript (Vite) : chat, détail des étapes, carte des tirs en SVG, simulateur de xG cliquable |
| Évaluation | 40 questions de référence et 16 réservées, réponses attendues recalculées en SQL, lancée avec un vrai LLM sur GitHub Actions |
| Industrialisation | Docker multi-étapes, Docker Compose (application + Ollama + Prometheus), CI GitHub Actions, 103 tests Python, 3 tests web et 7 tests de la démo |
| LLM au choix | Tout serveur compatible OpenAI : **Ollama ou vLLM en local** (données qui ne sortent pas de la machine), Mistral, OpenAI |

## Architecture

```mermaid
flowchart LR
    SB[(StatsBomb<br/>Open Data)] -->|téléchargement| RAW[JSON bruts]
    RAW -->|build + contrôles qualité| DB[(DuckDB<br/>tables + vues)]
    DB -->|features| XG[Modèle xG<br/>scikit-learn + MLflow]
    XG -->|xG hors échantillon| DB

    subgraph Agent LangGraph
        A[LLM] -->|appels d'outils| T[Outils]
        T --> A
        A -->|réponse| V{Vérification<br/>des chiffres}
        V -->|chiffre non sourcé| A
    end

    DB --> T
    XG --> T
    API[FastAPI<br/>SSE + /metrics] --> A
    UI[React / TypeScript] --> API
    MCP[Serveur MCP] --> T
    P[Prometheus] --> API
```

![Interface React](docs/interface.png)

*Interface React sur les vraies données et les vrais outils. Le texte de la réponse vient ici du LLM de test, d'où les
durées à 0 ms.*

## Résultats du modèle xG

Le modèle est entraîné sur la Ligue 1 et la Coupe du monde 2022, puis testé sur l'**Euro 2024**, une
compétition qu'il n'a jamais vue. Il est comparé au xG de StatsBomb, le modèle professionnel fourni avec les données, et à une
référence naïve qui donne la même probabilité à tous les tirs.

| Modèle (Euro 2024, 1 304 tirs hors penaltys) | Log-loss ↓ | Brier ↓ | ROC-AUC ↑ | xG total (98 buts réels) |
| --- | --- | --- | --- | --- |
| Notre modèle (régression logistique) | 0,238 | 0,065 | 0,762 | 117,2 |
| xG StatsBomb (référence professionnelle) | 0,225 | 0,062 | 0,787 | 111,4 |
| Probabilité constante | 0,274 | 0,071 | 0,500 | 144,9 |

Avec environ 3 000 tirs d'entraînement, le modèle s'approche de la référence professionnelle. La régression
logistique bat le gradient boosting en validation croisée : avec peu de données, le modèle le plus simple
généralise mieux. Les deux modèles surestiment le nombre de buts de l'Euro 2024 : les tirs y ont été moins souvent
convertis que dans les données d'entraînement.

Rapport complet et courbe de calibration : [reports/xg_report.md](reports/xg_report.md). Ces chiffres sont
recalculés à chaque `make train`.

## L'idée centrale : contrôler chaque chiffre

Un LLM peut écrire « Messi a marqué 9 buts » avec assurance. Ici, après chaque réponse, un nœud du graphe
extrait les nombres du texte (« 13,87 », « 1 304 », « 25,8 % », « douze buts ») et regarde le mot voisin pour savoir
à quel champ les comparer : « 8 buts » est cherché dans les buts, pas dans les tirs ni les minutes. Un nombre passe :

1. s'il figure dans ce champ d'un résultat d'outil, à l'arrondi près, ou s'il en est le total sur plusieurs lignes ;
2. ou s'il se déduit de deux chiffres d'une même ligne (8 − 4,23 = 3,77 ; 8 / 31 = 25,8 %), ou de deux valeurs du
   même champ quand la phrase compare (« 3 buts de plus ») ;
3. ou s'il figure dans la question, sauf s'il affirme une statistique : « Oui, 47 buts » reste vérifié.

Les années et les saisons sont ignorées. Un chiffre non sourcé renvoie l'agent corriger sa réponse, une fois. Si
le problème persiste, la réponse est affichée avec un avertissement visible plutôt que masquée. « N'a marqué aucun
but » compte comme le nombre 0 : il doit être dans les données, car « aucune donnée » ne veut pas dire « zéro ».

**Ce que le vérificateur laisse passer.** La première version acceptait toujours 0, 1, 2 et 3, et cherchait chaque
nombre dans tous les champs à la fois : « Mbappé a marqué 2 buts » passait, alors que la donnée dit 8. Mesure sur la
vraie base avec `python -m football_agent.eval.verifier_bench` :

| Mesure | Première version | Version actuelle |
| --- | --- | --- |
| « X a marqué N buts », tous les N faux de 0 à 12 (3 303 phrases) | 52 % acceptés | **0 %** |
| Quatre phrases types, un nombre remplacé par une valeur proche (14 470) | 61 % acceptés | **6 %** |
| Vrais nombres refusés à tort (3 025) | 0 % | 0 % |

Sur des résultats à plusieurs lignes (équipes, classements), le taux restant est plus haut, 8 à 15 % sur mes essais :
un nombre pris sur une autre ligne du même champ passe encore. Le vérificateur contrôle la nature du chiffre, pas le
sujet de la phrase. Ces phrases viennent de gabarits ; les résultats avec un vrai LLM sont en haut de page.

## Démarrage

### Avec Docker (le plus simple)

```bash
docker compose up --build        # application + Ollama ; le modèle LLM se télécharge au premier lancement
# → http://localhost:8000
```

La construction de l'image télécharge les données, construit la base et entraîne le modèle xG.

### En local

```bash
python -m venv .venv && source .venv/bin/activate
make install          # dépendances Python et web
make all              # données (≈ 540 Mo de JSON téléchargés, ≈ 15 s de traitement) + modèle xG
make web              # construit l'interface
ollama pull qwen2.5:7b-instruct   # ou configurer une API dans .env (voir .env.example)
make api              # → http://localhost:8000
```

Sous Windows sans `make` : activer l'environnement avec `.venv\Scripts\activate`, puis lancer directement les
commandes du [Makefile](Makefile), par exemple `python -m football_agent.data.download`,
`python -m football_agent.data.build`, `python -m football_agent.ml.train`, puis
`uvicorn football_agent.api.main:app --port 8000`. Arrêtez l'API avant de reconstruire la base ou de réentraîner
le modèle : DuckDB n'autorise qu'un seul processus en écriture.

En ligne de commande :

```bash
fa-ask --trace "Quel est le bilan du PSG contre Marseille ?"
```

Comme serveur MCP, par exemple dans Claude Desktop :

```json
{ "mcpServers": { "football": { "command": "fa-mcp" } } }
```

`fa-mcp --http` sert les mêmes outils en HTTP sur `http://127.0.0.1:8765/mcp`.

## Démo : rejeu d'exécutions réelles

Ouvrez [`demo/index.html`](demo/index.html) depuis un clone du dépôt : pas de serveur, pas de dépendance, pas de requête
réseau. On choisit un modèle et une question, et on voit chaque étape enregistrée : outil appelé, requête SQL, données
reçues, contrôle des chiffres, correction, réponse, durée. Les 112 réponses y sont toutes ; dix sont commentées, dont
sept échecs. Le champ de recherche filtre les questions enregistrées et le dit quand il n'y en a pas.

Elle remplace une première démo qui répondait par des règles en JavaScript, sans LLM : à « Combien de buts Haaland a
marqué ? », elle répondait 465 avec la mention « Chiffres vérifiés ». Mise à jour et copie dans un autre site :
[demo/README.md](demo/README.md).

## Évaluation de l'agent

```bash
make eval    # avec le LLM configuré → reports/agent_eval.json et .md
```

Le workflow [eval-llm.yml](.github/workflows/eval-llm.yml) fait la même chose sans rien installer (onglet Actions, *Run
workflow*) : il charge le modèle avec Ollama, pose les questions et garde chaque exécution sur la branche `eval-results`.
Il dure environ 30 minutes.

- [golden.yaml](src/football_agent/eval/golden.yaml), 40 questions : 30 chiffrées et 10 auxquelles il faut répondre
  « je ne sais pas » (joueur absent, compétition hors des données, hors sujet).
- [holdout.yaml](src/football_agent/eval/holdout.yaml), 16 questions réservées : 12 et 4.
- Les réponses attendues sont recalculées en SQL. « 7 matchs » n'est pas accepté quand on attend 7 buts. Refuser tout en
  avançant un chiffre sans source compte comme faux.

**Ce que la première mesure a révélé**
([exécution](https://github.com/AmineOub-code/football-analyst-agent/actions/runs/51120079964) : 22 et 26 réponses justes
sur 40, contre 25 et 27 après corrections, sur ces mêmes questions, donc un gain optimiste) :

- le 7b renvoyait parfois un message vide (cause non établie, modèle ou serveur), et le graphe le prenait pour une
  réponse. L'agent lui demande maintenant de recommencer. Sur les 11 cas de la deuxième mesure, un seul finit en réponse juste ;
- sans aucune donnée, les outils renvoyaient un bilan à zéro, et le LLM concluait « il n'a pas marqué » ;
- le vérificateur refusait deux nombres vrais, dont un que la reprise a rendu faux.

J'ai aussi corrigé la notation après lecture des réponses, puis renoté les réponses enregistrées des deux mesures sans
rappeler le LLM. Les notes d'origine restent sur la branche `eval-results`.

## Tests

```bash
make test
```

Les 103 tests Python font tourner tout le pipeline sur un petit jeu de données synthétique au format StatsBomb :
construction de la base, contrôles qualité, entraînement, outils, graphe de l'agent (avec un faux LLM scripté),
API, CLI, évaluation et serveur MCP. Ils tournent en quelques secondes, sans réseau ni GPU, et c'est ce que vérifie la
CI. Les 7 tests de la démo (`node --test demo/tests/*.test.js`) tournent sur les exécutions publiées.

## Structure

```text
src/football_agent/
├── data/        download.py · build.py (DuckDB + vues) · quality.py
├── ml/          features.py · train.py (xG, validation, MLflow, rapport)
├── agent/       tools.py · sql_guard.py · verifier.py · graph.py (LangGraph) · prompts.py · llm.py · cli.py
├── api/         main.py (FastAPI, SSE, Prometheus, interface)
├── eval/        golden.yaml · holdout.yaml · run_eval.py · report.py · verifier_bench.py
└── mcp_server.py
web/             React + TypeScript (Vite)
demo/            rejeu : index.html · football-replay.js · football-replay-data.js · comments.yaml · tests/
tests/           103 tests, données synthétiques
```

## Limites

- En Ligue 1, les données ouvertes ne contiennent que les matchs du PSG. Les statistiques des autres clubs
  ne portent donc que sur leurs matchs contre Paris. L'agent le sait et le rappelle.
- Le modèle xG n'utilise pas la hauteur du ballon ni la vitesse de l'action, que les modèles professionnels
  exploitent.
- Le vérificateur contrôle d'où vient un chiffre, pas s'il répond à la question. Il laisse passer une requête SQL à
  laquelle il manque un filtre, une réponse sur l'Euro 2024 à une question sur l'Euro 2020, ou le chiffre d'un joueur
  attribué à un autre. Un `COUNT` à zéro dû à un filtre faux passe aussi pour un vrai zéro.
- Les mots ne sont pas contrôlés : « 661 minutes pour l'Algérie » est compté juste alors que le joueur est marocain. « Un
  but », en lettres, n'est pas contrôlé non plus.
- Le LLM annonce parfois une requête au lieu de l'exécuter, et l'agent prend cette annonce pour une réponse.
- Seuls deux petits modèles ont été mesurés, une fois chacun. Aucun grand modèle ne l'a été.

## Données

Données : [StatsBomb Open Data](https://github.com/statsbomb/open-data). Les fichiers bruts ne sont pas dans ce
dépôt : ils sont téléchargés par `make data`. La démo contient en revanche un extrait
(`demo/football-replay-data.js` : les lignes reçues par l'agent pendant les exécutions). Toute publication d'analyses
tirées de ces données doit citer StatsBomb comme source et afficher son logo, conformément à leurs conditions
d'utilisation.

## Auteur

Le code est développé avec des assistants IA. Les mesures viennent des exécutions liées plus haut.

Amine Oubraim, ingénieur Arts et Métiers et diplômé du Master Systèmes Avancés et Robotique de Sorbonne
Université. [LinkedIn](https://www.linkedin.com/in/amine-o-11769a202)
