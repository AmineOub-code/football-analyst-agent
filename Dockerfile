# syntax=docker/dockerfile:1
# Image unique : API FastAPI + interface React + base DuckDB + modèle xG.
# Les données StatsBomb sont téléchargées et transformées pendant la construction (étape « data ») ;
# l'image finale ne contient que la base (≈ 35 Mo) et le modèle, pas les JSON bruts.

# ---------- 1. Interface web
FROM node:22-alpine AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

# ---------- 2. Dépendances Python
FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 \
    FA_HOME=/app
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install ".[mcp]"

# ---------- 3. Données et modèle
FROM base AS data
RUN pip install ".[ml]"
RUN python -m football_agent.data.download \
 && python -m football_agent.data.build \
 && python -m football_agent.ml.train \
 && rm -rf data/raw

# ---------- 4. Image finale
FROM base AS runtime
COPY --from=data /app/data/football.duckdb ./data/football.duckdb
COPY --from=data /app/models ./models
COPY --from=data /app/reports ./reports
COPY --from=web /web/dist ./web/dist
RUN useradd --create-home --uid 1000 app && chown -R app /app
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/health')"
CMD ["uvicorn", "football_agent.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
