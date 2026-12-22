# Démo : rejeu d'exécutions réelles

La page rejoue ce que l'agent LangGraph a fait quand un vrai LLM a traité les 40 questions de
[golden.yaml](../src/football_agent/eval/golden.yaml) et les 16 du jeu réservé
[holdout.yaml](../src/football_agent/eval/holdout.yaml), avec deux modèles : outils appelés, requêtes SQL, données reçues, contrôle des
chiffres, correction, réponse, durées. Rien n'est trié : les échecs y sont, certains avec un commentaire.

Elle ne contient pas de modèle et ne calcule aucune réponse. Le champ de recherche filtre les questions enregistrées ;
s'il n'y a pas de correspondance, la page le dit.

| Fichier | Rôle |
| --- | --- |
| `football-replay.js` | Affichage. JavaScript pur, sans dépendance ni appel réseau. Crée son contenu et son style |
| `football-replay-data.js` | Exécutions enregistrées. Généré, ne pas modifier |
| `comments.yaml` | Commentaires écrits à la main, par modèle et par question |
| `index.html` | Page autonome : ouvrir le fichier suffit |

## Mettre à jour les exécutions

1. Onglet Actions, « Évaluation avec un vrai LLM », *Run workflow*.
2. Récupérer `agent_eval.json` : artefact `rapport`, ou branche `eval-results`, dossier au numéro de l'exécution. Le
   copier dans `reports/`.
3. Adapter `comments.yaml`, puis `make demo` : le rapport et les données sont refaits depuis
   `reports/agent_eval.json`, et les tests passent sur ces données.

## Recopier la démo dans un autre site

Copier `football-replay.js` et `football-replay-data.js`, puis ajouter à l'endroit voulu :

```html
<div id="fa-replay"></div>
<script src="js/football-replay-data.js"></script>
<script src="js/football-replay.js"></script>
```

- Couleurs : la démo reprend les variables CSS du site si elles existent (`--surface`, `--paper`, `--ink`, `--muted`,
  `--line`, `--accent`, `--accent-soft`, `--signal`, `--ok`, `--bad`, `--code-bg`, `--code-ink`, `--mono`), sinon des
  couleurs claires par défaut. Toutes les classes commencent par `fr-`.
- Portfolio d'Amine : son chargeur (`js/site.js`) lit `data-scripts`. Une seule ligne suffit alors :
  `<div id="fa-replay" data-scripts="js/football-replay-data.js js/football-replay.js"><p class="fa-answer">Chargement…</p></div>`
- Politique de sécurité (CSP) : la démo ajoute une balise `<style>`, il faut donc `style-src 'unsafe-inline'`.
- Chargement différé : charger les deux scripts plus tard fonctionne aussi. `FootballReplay.init(element, FA_REPLAY)`
  démarre la démo dans un autre élément.
- Remplacement de l'ancienne démo : retirer le bloc `fa-demo:start` … `fa-demo:end`, `football-agent.js`,
  `football-agent-data.js`, et la fonction serveur qui les utilisait. L'ancienne version répondait par règles, sans
  LLM, et pouvait afficher « Chiffres vérifiés » sur une réponse hors sujet.
