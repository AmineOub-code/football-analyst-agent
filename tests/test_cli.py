"""Messages d'erreur du CLI quand le LLM ou la base sont absents."""

from __future__ import annotations

import httpx
import pytest
from openai import APIConnectionError

from football_agent.agent import cli


def _ask(monkeypatch, exc: Exception) -> str:
    def boom(question: str, trace: bool) -> None:
        raise exc

    monkeypatch.setattr(cli, "_run", boom)
    monkeypatch.setattr("sys.argv", ["fa-ask", "question"])
    with pytest.raises(SystemExit) as info:
        cli.main()
    return str(info.value)


def test_llm_injoignable(monkeypatch):
    msg = _ask(monkeypatch, APIConnectionError(request=httpx.Request("POST", "http://localhost:11434/v1")))
    assert "impossible de joindre le LLM" in msg
    assert ".env.example" in msg


def test_base_absente(monkeypatch):
    msg = _ask(monkeypatch, FileNotFoundError("Base introuvable : data/football.duckdb. Lancez `make data` d'abord."))
    assert msg.startswith("Erreur : Base introuvable")
