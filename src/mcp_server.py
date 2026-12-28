"""
mcp_server.py — BONUS MCP : expose les outils d'AMR Compass via un serveur MCP (Model Context Protocol).

N'importe quel client MCP (Claude Desktop, MCP Inspector, un autre agent...) peut alors utiliser :
  - amr_database_schema : schéma de la base SQL ;
  - amr_query_database  : requête SQL SELECT en lecture seule ;
  - amr_search_documents: recherche sémantique dans les 4 documents officiels.

Lancement (transport stdio) :
    python -m src.mcp_server
Test avec l'inspecteur officiel :
    npx @modelcontextprotocol/inspector python -m src.mcp_server
"""

try:                                                   # mcp >= 2.0
    from mcp.server.mcpserver import MCPServer as _Server
except ImportError:                                    # mcp 1.x
    from mcp.server.fastmcp import FastMCP as _Server

from src.database import get_schema, rows_to_text, run_readonly_query
from src.retriever import format_source, retrieve

server = _Server("amr-compass")


@server.tool()
def amr_database_schema() -> str:
    """Schéma de la base SQL AMR Compass (tables bacteries, antibiotiques, resistances et clés étrangères)."""
    return get_schema()


@server.tool()
def amr_query_database(sql: str) -> str:
    """Exécute une requête SQL SELECT en lecture seule sur la base de surveillance de la résistance
    aux antibiotiques en Tunisie. Les requêtes d'écriture sont refusées."""
    try:
        return rows_to_text(run_readonly_query(sql))
    except Exception as e:
        return f"Erreur : {e}"


@server.tool()
def amr_search_documents(query: str, k: int = 5) -> str:
    """Recherche sémantique dans les documents officiels sur la RAM en Tunisie (plan national 2019,
    MPTF 2023, Bulletin OMS 2025, EMHJ 2026). Renvoie les passages avec document, année et page."""
    chunks = retrieve(query, max(1, min(k, 10)))
    return "\n\n".join(f"[{i}] {format_source(c)} (score {c['score']:.2f})\n{c['content']}"
                       for i, c in enumerate(chunks, 1))


if __name__ == "__main__":
    server.run()   # transport stdio par défaut
