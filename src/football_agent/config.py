"""Configuration centrale, lue depuis l'environnement (préfixe FA_) ou un fichier .env."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Racine du projet : le dépôt cloné si on travaille depuis les sources, sinon FA_HOME ou le dossier courant
# (cas d'une installation en paquet, par exemple dans l'image Docker).
_SRC_ROOT = Path(__file__).resolve().parents[2]
ROOT = (
    Path(os.environ["FA_HOME"])
    if "FA_HOME" in os.environ
    else _SRC_ROOT
    if (_SRC_ROOT / "pyproject.toml").exists()
    else Path.cwd()
)

# Compétitions StatsBomb Open Data retenues : (competition_id, season_id, libellé court)
COMPETITIONS: list[tuple[int, int, str]] = [
    (7, 108, "Ligue 1 2021/2022"),  # matchs du PSG uniquement dans les données ouvertes
    (7, 235, "Ligue 1 2022/2023"),  # idem
    (43, 106, "Coupe du monde 2022"),
    (55, 282, "Euro 2024"),
]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="FA_", env_file=".env", extra="ignore")

    data_dir: Path = ROOT / "data"
    db_path: Path = ROOT / "data" / "football.duckdb"
    model_path: Path = ROOT / "models" / "xg_model.joblib"
    reports_dir: Path = ROOT / "reports"
    statsbomb_base_url: str = "https://raw.githubusercontent.com/statsbomb/open-data/master/data"

    # LLM : n'importe quel serveur compatible OpenAI (Ollama, vLLM, Mistral, OpenAI...)
    llm_base_url: str = "http://localhost:11434/v1"
    llm_api_key: str = "ollama"
    llm_model: str = "qwen2.5:7b-instruct"
    llm_temperature: float = 0.0
    llm_timeout_s: float = 120.0  # à augmenter pour un modèle local sur processeur
    agent_max_steps: int = 8
    sql_row_limit: int = 200
    sql_timeout_s: float = 5.0


@lru_cache
def get_settings() -> Settings:
    return Settings()
