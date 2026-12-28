"""
llm.py — Accès au LLM local (Ollama) via LangChain, avec comptage des appels et des tokens.

Chaque appel renvoie le texte ET ses mesures (tokens d'entrée / de sortie, durée),
pour la traçabilité et pour l'étude comparative RAG classique vs Agentic RAG.
"""

import json
import re
import time
from functools import lru_cache

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_ollama import ChatOllama

from src.config import AGENT_OPTIONS, KEEP_ALIVE
from src.generator import resolve_model
from src.config import AGENT_MODEL


@lru_cache(maxsize=4)
def get_llm(json_mode: bool) -> ChatOllama:
    """Deux clients : un en mode JSON (sorties structurées), un en texte libre."""
    return ChatOllama(
        model=resolve_model(AGENT_MODEL),
        temperature=AGENT_OPTIONS["temperature"],
        num_ctx=AGENT_OPTIONS["num_ctx"],
        num_predict=AGENT_OPTIONS["num_predict"],
        keep_alive=KEEP_ALIVE,
        format="json" if json_mode else None,
    )


def model_name() -> str:
    return resolve_model(AGENT_MODEL)


def call_llm(system: str, user: str, json_mode: bool = False) -> tuple[str, dict]:
    """Appelle le LLM. Renvoie (texte, mesures) ; mesures = {tokens_in, tokens_out, seconds}."""
    t0 = time.time()
    msg = get_llm(json_mode).invoke([SystemMessage(content=system), HumanMessage(content=user)])
    usage = getattr(msg, "usage_metadata", None) or {}
    return str(msg.content).strip(), {
        "tokens_in": int(usage.get("input_tokens", 0) or 0),
        "tokens_out": int(usage.get("output_tokens", 0) or 0),
        "seconds": round(time.time() - t0, 2),
    }


def parse_json(text: str) -> dict:
    """Lit la réponse JSON du LLM, même si elle est entourée de texte ou de ```json ... ```."""
    text = text.strip()
    try:
        data = json.loads(text)
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.DOTALL)
        if m:
            try:
                data = json.loads(m.group(0))
                return data if isinstance(data, dict) else {}
            except json.JSONDecodeError:
                pass
    return {}
