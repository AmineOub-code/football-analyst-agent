"""Pipeline complet sur données synthétiques : base DuckDB + modèle xG, construits une fois par session."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from football_agent import config


@pytest.fixture(scope="session")
def workdir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("fa")
    os.environ["FA_DATA_DIR"] = str(root / "data")
    os.environ["FA_DB_PATH"] = str(root / "data" / "football.duckdb")
    os.environ["FA_MODEL_PATH"] = str(root / "models" / "xg_model.joblib")
    os.environ["FA_REPORTS_DIR"] = str(root / "reports")
    os.environ["MLFLOW_TRACKING_URI"] = f"file://{root / 'mlruns'}"
    config.get_settings.cache_clear()
    from football_agent.agent import tools

    tools.load_model.cache_clear()
    from tests.synthetic import write_raw

    write_raw(root / "data" / "raw")
    return root


@pytest.fixture(scope="session")
def built_db(workdir: Path) -> Path:
    from football_agent.data.build import build

    build()
    return config.get_settings().db_path


@pytest.fixture(scope="session")
def trained(built_db: Path) -> dict:
    from football_agent.ml.train import train

    return train()


@pytest.fixture(scope="session")
def toolbox(trained: dict):
    from football_agent.agent.tools import FootballDB, Toolbox

    return Toolbox(FootballDB())
