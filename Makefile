.PHONY: install data train all test lint web dev api eval mcp docker clean demo

PY ?= python

install:            ## Dépendances Python (+ outils de dev) et web
	$(PY) -m pip install -e ".[ml,mcp,dev]"
	cd web && npm ci

data:               ## Télécharge StatsBomb Open Data et construit la base DuckDB
	$(PY) -m football_agent.data.download
	$(PY) -m football_agent.data.build

train:              ## Entraîne et évalue le modèle xG (rapport dans reports/)
	$(PY) -m football_agent.ml.train

all: data train     ## Données + modèle

test:               ## Tests Python (données synthétiques, faux LLM), web et démo navigateur
	$(PY) -m pytest
	cd web && npm test
	node --test demo/tests/*.test.js

demo:               ## Refait le rapport et les données de la démo depuis reports/agent_eval.json, puis teste la démo
	$(PY) -m football_agent.eval.report reports/agent_eval.json
	node --test demo/tests/*.test.js

lint:
	ruff check src tests && ruff format --check src tests

web:                ## Construit l'interface (servie ensuite par l'API)
	cd web && npm run build

api:                ## API + interface construite sur http://localhost:8000
	uvicorn football_agent.api.main:app --reload --port 8000

dev:                ## API (8000) + interface en rechargement à chaud (5173)
	$(MAKE) -j2 api web-dev

web-dev:
	cd web && npm run dev

eval:               ## Évalue l'agent avec le LLM configuré (reports/agent_eval.json et .md)
	$(PY) -m football_agent.eval.run_eval

mcp:                ## Serveur MCP (stdio)
	$(PY) -m football_agent.mcp_server

docker:             ## Image complète + Ollama
	docker compose up --build

clean:
	rm -rf data models mlruns web/dist .pytest_cache
