# Football Analyst Agent

Un analyste football IA, de bout en bout : des données brutes StatsBomb jusqu'à un agent LangGraph qui répond
en français, et dont **chaque chiffre est vérifié contre les données** avant d'être affiché.

> « Combien de buts Mbappé a-t-il marqués à la Coupe du monde 2022, et pour combien de xG ? »
> → l'agent appelle par exemple `player_stats`, répond « 8 buts pour 4,23 xG », et un vérificateur contrôle que
> 8 et 4,23 viennent bien du résultat de l'outil. Un chiffre inventé déclenche une correction automatique.

![Interface](docs/interface.png)

*Capture de l'interface sur les vraies données et les vrais outils ; le texte de la réponse vient ici du LLM de
test du projet. Les résultats avec un vrai modèle sont mesurés par `make eval`.*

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
| Évaluation | 20 questions de référence dont les réponses attendues sont recalculées en SQL : exactitude, choix des outils, latence, tokens |
| Industrialisation | Docker multi-étapes, Docker Compose (application + Ollama + Prometheus), CI GitHub Actions, 67 tests Python et 3 tests web |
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

## L'idée centrale : un agent qui n'invente pas de chiffres

Un LLM peut écrire « Messi a marqué 9 buts » avec assurance. Ici, après chaque réponse, un nœud du graphe
extrait tous les nombres du texte (« 13,87 », « 1 304 », « 25,8 % ») et vérifie que chacun :

1. figure dans un résultat d'outil, à l'arrondi de la réponse près ;
2. ou se déduit de deux chiffres de synthèse par une différence, un ratio ou un pourcentage (8 − 4,23 = 3,77) ;
3. ou figure déjà dans la question.

Les années et les saisons sont ignorées. Un chiffre non sourcé renvoie l'agent corriger sa réponse, une fois. Si
le problème persiste, la réponse est affichée avec un avertissement visible plutôt que masquée. Les déductions
ne portent que sur les chiffres de synthèse, pas sur les centaines de coordonnées d'une carte des tirs : sinon
presque n'importe quel nombre finirait par « s'expliquer ». Ce cas est couvert par les tests.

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

## Évaluation de l'agent

```bash
make eval    # → reports/agent_eval.md
```

Les 20 questions de [golden.yaml](src/football_agent/eval/golden.yaml) couvrent les statistiques de joueurs,
les résultats d'équipes, les classements en SQL, le modèle xG, et deux questions pièges auxquelles l'agent doit
refuser de répondre (joueur absent, match hors du périmètre des données). Les réponses attendues ne sont pas
écrites à la main : elles sont recalculées en SQL sur la base.

Les résultats dépendent du LLM choisi. Le rapport indique le modèle utilisé.

## Tests

```bash
make test
```

Les 67 tests Python font tourner tout le pipeline sur un petit jeu de données synthétique au format StatsBomb :
construction de la base, contrôles qualité, entraînement, outils, graphe de l'agent (avec un faux LLM scripté),
API, CLI, évaluation et serveur MCP. Ils tournent en quelques secondes, sans réseau ni GPU, et c'est ce que vérifie
la CI.

## Structure

```text
src/football_agent/
├── data/        download.py · build.py (DuckDB + vues) · quality.py
├── ml/          features.py · train.py (xG, validation, MLflow, rapport)
├── agent/       tools.py · sql_guard.py · verifier.py · graph.py (LangGraph) · prompts.py · llm.py · cli.py
├── api/         main.py (FastAPI, SSE, Prometheus, interface)
├── eval/        golden.yaml · run_eval.py
└── mcp_server.py
web/             React + TypeScript (Vite)
tests/           67 tests, données synthétiques
```

## Limites

- En Ligue 1, les données ouvertes ne contiennent que les matchs du PSG. Les statistiques des autres clubs
  ne portent donc que sur leurs matchs contre Paris. L'agent le sait et le rappelle.
- Le modèle xG n'utilise pas la hauteur du ballon ni la vitesse de l'action, que les modèles professionnels
  exploitent.
- Le vérificateur contrôle les chiffres, pas le raisonnement : une réponse peut citer un vrai chiffre dans un
  mauvais contexte. L'évaluation sur golden.yaml sert à mesurer ce risque.

## Données

Données : [StatsBomb Open Data](https://github.com/statsbomb/open-data). Elles ne sont pas redistribuées dans ce
dépôt : elles sont téléchargées par `make data`. Toute publication d'analyses tirées de ces données doit citer
StatsBomb comme source et afficher son logo, conformément à leurs conditions d'utilisation.

## Auteur

Amine Oubraim, ingénieur Arts et Métiers et diplômé du Master Systèmes Avancés et Robotique de Sorbonne
Université. [LinkedIn](https://www.linkedin.com/in/amine-o-11769a202)
