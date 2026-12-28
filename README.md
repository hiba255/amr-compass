# AMR Compass

Assistant sur la résistance aux antimicrobiens (RAM) en Tunisie, développé en deux étapes :

1. **RAG classique**  : répond à partir de 4 documents officiels, en citant le document, l'année et la page.
2. **Agentic RAG multi-sources**  : un orchestrateur choisit des agents spécialisés (Documents, SQL, Web), puis un agent Vérificateur contrôle la réponse avant de l'afficher.

Module Prompt Engineering & Agentic IA, 5e année Génie Informatique DS, 2026-2027.
Le LLM tourne en local avec Ollama : aucune clé API, aucune donnée envoyée à un service externe (sauf la requête de recherche Web).

## Stack

| Rôle | Outil |
|---|---|
| Parsing des PDF (texte, tableaux, 2 colonnes) | pdfplumber |
| Découpage | LangChain RecursiveCharacterTextSplitter (1000 caractères, recouvrement 150) |
| Embeddings | EmbeddingGemma via Ollama (768 dimensions) |
| Base vectorielle | FAISS IndexFlatIP (similarité cosinus), Top-5, seuil 0,50 |
| LLM | MedGemma 4B via Ollama (repli automatique : Gemma 3 4B) |
| Agents | LangGraph + LangChain (ChatOllama) |
| Base SQL | SQLite, lecture seule |
| Recherche Web | DuckDuckGo (ddgs), sans clé API |
| Interface | FastAPI + React (sans Node, fonctionne hors ligne) |
| Bonus | Serveur MCP |

## Architecture de l'Agentic RAG (multi-agent)

```mermaid
flowchart TD
    U[Utilisateur] --> G1[Garde-fou d'entrée]
    G1 -->|refus| F[Garde-fou de sortie]
    G1 --> O[Orchestrateur<br/>choisit les agents, réécrit la question]
    O -->|hors périmètre| F
    O --> D[Agent Documents<br/>retriever FAISS + reformulation]
    O --> S[Agent SQL<br/>texte vers SQL, lecture seule]
    O --> W[Agent Web<br/>DuckDuckGo + reformulation]
    D --> Y[Synthèse<br/>réponse citée D1 S1 W1]
    S --> Y
    W --> Y
    Y --> V[Vérificateur<br/>Reflection]
    V --> F
    F --> R[Réponse + sources + trace]
```

| Élément | Fichier | Fonctions principales |
|---|---|---|
| Graphe multi-agent, état, mémoire | `src/agentic/graph.py` | `build_graph()`, `run_agent()`, `orchestrator()`, `doc_agent()`, `sql_agent()`, `web_agent()`, `synthesizer()`, `verifier()` |
| Prompts | `src/agentic/prompts.py` | orchestrateur, SQL, reformulation, synthèse, vérificateur |
| Outils | `src/agentic/tools.py` | `doc_search()`, `web_search()`, outils LangChain `@tool` |
| Garde-fous | `src/agentic/guardrails.py` | `check_input()`, `clean_citations()`, `check_output()` |
| LLM | `src/agentic/llm.py` | `call_llm()`, `parse_json()` |
| Base SQL | `src/database.py`, `db/schema.sql`, `db/seed.sql` | `build_database()`, `get_schema()`, `run_readonly_query()` |
| Évaluation | `src/evaluate.py` | `run_comparison()`, `run_functional()`, `make_summary()` |
| Serveur MCP | `src/mcp_server.py` | `amr_database_schema`, `amr_query_database`, `amr_search_documents` |
| API + interface | `src/api.py`, `web/index.html` | `POST /api/agent`, `POST /api/ask` |

### Base SQL (`data/amr.db`)

| Table | Colonnes | Lignes |
|---|---|---|
| `bacteries` | id, nom, gram, famille | 5 |
| `antibiotiques` | id, molecule, classe, aware (Access / Watch / Reserve) | 12 |
| `resistances` | bacterie_id -> bacteries, antibiotique_id -> antibiotiques, annee, secteur, taux_pct, source, page | 13 |

Chaque taux de résistance vient des documents du corpus (colonnes `source` et `page`).
La base est ouverte en lecture seule (`mode=ro`), seules les requêtes `SELECT` sont acceptées et les résultats sont limités à 50 lignes.

## Installation

Prérequis : Python 3.11+ et [Ollama](https://ollama.com).

```bash
ollama pull embeddinggemma
ollama pull medgemma:4b          # ou gemma3:4b

git clone https://github.com/hiba255/amr-compass.git
cd amr-compass
python -m venv .venv
.venv\Scripts\activate           # Windows (macOS / Linux : source .venv/bin/activate)
pip install -r requirements.txt
```

## Utilisation

Construire l'index des documents et la base SQL (une fois) :

```bash
python -m src.parser
python -m src.chunker
python -m src.indexer
python -m src.database
```

Interface web (bascule RAG classique / Agentic RAG), puis ouvrir http://127.0.0.1:8000 :

```bash
python -m src.api
```

Ligne de commande :

```bash
python -m src.generator "question"                  # RAG classique
python -m src.agentic.graph "question" "suite"      # Agentic RAG (plusieurs questions = même conversation)
python -m src.database "SELECT * FROM bacteries"    # interroger la base
```

Tests et étude comparative :

```bash
python -m src.evaluate --functional    # tests fonctionnels -> results/functional_tests.md
python -m src.evaluate                 # RAG classique vs Agentic RAG -> results/comparison.csv
python -m src.evaluate --charts        # recalcule le résumé et les graphiques
```

Serveur MCP (transport stdio, attend un client MCP) :

```bash
python -m src.mcp_server
```

## Résultats

Même LLM (MedGemma 4B, CPU sans GPU), mêmes 10 questions :

| Système | Exactitude auto. | Temps moyen | Appels LLM | Tokens moyens |
|---|---|---|---|---|
| RAG classique | 0,80 | 41 s | 0,9 | 1 315 |
| Agentic, documents seuls (Q1-Q5) | 0,73 | 145 s | 2,8 | 3 390 |
| Agentic, 3 sources | 0,97 | 172 s | 3,9 | 5 068 |

À sources identiques, l'agent n'est pas meilleur que le RAG classique ; le gain vient de la base SQL, au prix d'un temps environ 4 fois plus long.
Détails : `results/summary.md`, `results/comparison.csv`, `results/functional_tests.md` et les graphiques du dossier `results/`.

## Mini-projet 1 : pipeline RAG classique

| Étape | Fichier | Fonctions |
|---|---|---|
| Chargement | `src/loader.py` | `load_documents()` |
| Parsing | `src/parser.py` | `parse_documents()`, `extract_text()`, `extract_tables()` |
| Découpage | `src/chunker.py` | `chunk_documents()` |
| Indexation | `src/indexer.py` | `embed_chunks()`, `build_index()`, `save_index()` |
| Recherche | `src/retriever.py` | `retrieve()`, `has_enough_context()` |
| Génération | `src/generator.py` | `build_prompt()`, `generate_answer()` |

Corpus (`data/raw/`) :

- Plan d'action national de lutte contre la RAM en Tunisie 2019-2023 (2019, FR)
- AMR MPTF Country Proposal, Tunisia (2023, EN)
- WHO definitions for Reserve antibiotics, Bulletin de l'OMS (2025, EN)
- Seven-year analysis of national antibiotic consumption in Tunisia, EMHJ (2026, EN)

## Structure du projet

```
amr-compass/
├── data/
│   ├── raw/            4 PDF du corpus
│   ├── processed/      blocks.jsonl, chunks.jsonl
│   └── amr.db          base SQLite
├── db/                 schema.sql, seed.sql
├── results/            évaluation (CSV, Markdown, graphiques)
├── src/
│   ├── agentic/        graphe multi-agent, prompts, outils, garde-fous
│   ├── config.py       paramètres
│   ├── loader.py  parser.py  chunker.py  indexer.py  retriever.py  generator.py
│   ├── database.py  evaluate.py  mcp_server.py
│   └── api.py          serveur FastAPI
├── vector_store/       index FAISS
├── web/                interface React
└── requirements.txt
```

## Avertissement

Outil éducatif. Il ne remplace pas un avis médical et ne donne aucune prescription ni posologie.
MedGemma est distribué sous les conditions Health AI Developer Foundations de Google.

## Auteur

Hiba Ben Selma — [GitHub](https://github.com/hiba255) · [LinkedIn](https://www.linkedin.com/in/hiba-ben-selma-5707b63b3)
