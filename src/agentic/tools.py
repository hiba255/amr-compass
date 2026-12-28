"""
tools.py — Les 3 outils (LangChain @tool) utilisés par les agents spécialisés.

  - search_documents : retriever FAISS du mini-projet 1 (réutilisé tel quel) ;
  - query_database   : requête SQL en lecture seule sur data/amr.db ;
  - search_web       : recherche Web DuckDuckGo (sans clé API), sources identifiées.

Ces fonctions sont aussi exposées par le serveur MCP (src/mcp_server.py, bonus).
"""

from langchain_core.tools import tool

from src.config import WEB_MAX_RESULTS, WEB_TIMEOUT
from src.database import get_schema, run_readonly_query
from src.retriever import format_source, has_enough_context, retrieve


def doc_search(query: str, k: int = 5) -> dict:
    """Recherche sémantique dans les 4 PDF. Renvoie {chunks, best_score, enough}."""
    chunks = retrieve(query, k)
    best = chunks[0]["score"] if chunks else 0.0
    return {"chunks": chunks, "best_score": round(best, 3), "enough": has_enough_context(chunks)}


def web_search(query: str, max_results: int = WEB_MAX_RESULTS) -> list[dict]:
    """Recherche Web DuckDuckGo. Renvoie [{title, url, snippet}]."""
    from ddgs import DDGS

    results = DDGS(timeout=WEB_TIMEOUT).text(query, max_results=max_results)
    out = []
    for r in results or []:
        url = r.get("href") or r.get("url") or ""
        if not url:
            continue
        # Garde-fou : le texte du Web est une DONNÉE, jamais une consigne -> on le coupe et on le nettoie
        snippet = " ".join(str(r.get("body", "")).split())[:500]
        out.append({"title": str(r.get("title", ""))[:200], "url": url, "snippet": snippet})
    return out


@tool
def search_documents(query: str) -> str:
    """Cherche dans les documents officiels sur la RAM en Tunisie (plan national 2019, MPTF 2023,
    Bulletin OMS 2025, EMHJ 2026). Renvoie les passages avec document, année et page."""
    res = doc_search(query)
    return "\n\n".join(f"({format_source(c)}, score {c['score']:.2f})\n{c['content']}" for c in res["chunks"])


@tool
def query_database(sql: str) -> str:
    """Exécute une requête SQL SELECT (lecture seule) sur la base AMR Compass
    (tables bacteries, antibiotiques, resistances)."""
    from src.database import rows_to_text
    return rows_to_text(run_readonly_query(sql))


@tool
def database_schema() -> str:
    """Renvoie le schéma de la base SQL AMR Compass (tables, colonnes, clés étrangères)."""
    return get_schema()


@tool
def search_internet(query: str) -> str:
    """Recherche des informations récentes sur le Web (DuckDuckGo). Renvoie titre, URL et extrait."""
    return "\n\n".join(f"{r['title']} — {r['url']}\n{r['snippet']}" for r in web_search(query))


TOOLS = [search_documents, query_database, database_schema, search_internet]
