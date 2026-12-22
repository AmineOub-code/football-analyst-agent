"""Fabrique du LLM : tout serveur compatible avec l'API OpenAI.

Exemples (variables d'environnement) :
- Ollama en local (par défaut) : FA_LLM_BASE_URL=http://localhost:11434/v1  FA_LLM_MODEL=qwen2.5:7b-instruct
- vLLM :                         FA_LLM_BASE_URL=http://localhost:8000/v1   FA_LLM_MODEL=Qwen/Qwen2.5-7B-Instruct
- Mistral :                      FA_LLM_BASE_URL=https://api.mistral.ai/v1  FA_LLM_MODEL=mistral-small-latest
- OpenAI :                       FA_LLM_BASE_URL=https://api.openai.com/v1  FA_LLM_MODEL=gpt-4o-mini
Le modèle doit savoir appeler des outils (function calling).
"""

from __future__ import annotations

from langchain_openai import ChatOpenAI

from football_agent.config import Settings, get_settings


def get_llm(settings: Settings | None = None) -> ChatOpenAI:
    s = settings or get_settings()
    return ChatOpenAI(
        model=s.llm_model,
        base_url=s.llm_base_url,
        api_key=s.llm_api_key,
        temperature=s.llm_temperature,
        timeout=s.llm_timeout_s,
        max_retries=2,
    )
