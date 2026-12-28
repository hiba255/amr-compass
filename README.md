# AMR Compass

Assistant sur la résistance aux antimicrobiens (RAM) en Tunisie, en deux versions :

1. **RAG classique** (mini-projet 1) : répond à partir de 4 documents officiels, avec le document, l'année et la page.
2. **Agentic RAG multi-sources** (mini-projet 2) : un orchestrateur choisit des agents spécialisés
   (Documents, SQL, Web), puis un vérificateur contrôle la réponse avant de l'afficher.

Module Prompt Engineering & Agentic IA, 2026-2027. Le LLM tourne en local avec Ollama : aucune clé API.

## Architecture de l'Agentic RAG (multi-agent, LangGraph)

```mermaid
flowchart TD
    U[Utilisateur] --> G1[Garde-fou d'entrée]
    G1 -->|refus| F[Garde-fou de sortie]
    G1 --> O[Orchestrateur<br/>choisit les agents, réécrit la question]
    O -->|hors périmètre| F
    O --> D[Agent Documents<br/>retriever FAISS + reformulation]
    O --> S[Agent SQL<br/>texte vers SQL, lecture seule, correction d'erreur]
    O --> W[Agent Web<br/>DuckDuckGo + reformulation]
    D --> Y[Synthèse<br/>réponse citée D1 S1 W1]
    S --> Y
    W --> Y
    Y --> V[Vérificateur<br/>Reflection : contrôle et corrige]
    V --> F
    F --> R[Réponse + sources + trace]
```

| Élément | Fichier | Fonctions |
|---|---|---|
| Graphe multi-agent, état, mémoire | `src/agentic/graph.py` | `build_graph()`, `run_agent()`, `orchestrator()`, `doc_agent()`, `sql_agent()`, `web_agent()`, `synthesizer()`, `verifier()`, `finalize()` |
| Prompts | `src/agentic/prompts.py` | orchestrateur, SQL, reformulation, synthèse, vérificateur |
| Outils | `src/agentic/tools.py` | `doc_search()`, `web_search()`, outils LangChain `@tool` |
| Garde-fous | `src/agentic/guardrails.py` | `check_input()`, `clean_citations()`, `check_output()` |
| LLM (LangChain + Ollama) | `src/agentic/llm.py` | `call_llm()`, `parse_json()` |
| Base SQL | `src/database.py`, `db/schema.sql`, `db/seed.sql` | `build_database()`, `get_schema()`, `run_readonly_query()` |
| Évaluation | `src/evaluate.py` | `run_comparison()`, `run_functional()`, `make_summary()` |
| Bonus MCP | `src/mcp_server.py` | `amr_query_database`, `amr_database_schema`, `amr_search_documents` |
| API + interface | `src/api.py`, `web/index.html` | `POST /api/agent`, `POST /api/ask` |

### Base SQL (`data/amr.db`, SQLite)

- `bacteries` (id, nom, gram, famille)
- `antibiotiques` (id, molecule, classe, aware) : catégorie AWaRe de l'OMS
- `resistances` (bacterie_id -> bacteries, antibiotique_id -> antibiotiques, annee, secteur, taux_pct, source, page)

Les chiffres viennent des documents du corpus (colonnes `source` et `page`). La base est ouverte en lecture seule
et seules les requêtes `SELECT` sont acceptées.

## Installation

Prérequis : Python 3.11+ et [Ollama](https://ollama.com).

```bash
ollama pull embeddinggemma
ollama pull medgemma:4b          # ou gemma3:4b (utilisé automatiquement si MedGemma est absent)

git clone https://github.com/hiba255/amr-compass.git
cd amr-compass
python -m venv .venv
.venv\Scripts\activate           # Windows (macOS/Linux : source .venv/bin/activate)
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

Interface web (choix RAG classique / Agentic RAG), puis ouvrir http://127.0.0.1:8000 :

```bash
python -m src.api
```

Ligne de commande :

```bash
python -m src.generator "question"                    # RAG classique
python -m src.agentic.graph "question" "suite"        # Agentic RAG (plusieurs questions = même conversation)
python -m src.database "SELECT * FROM bacteries"      # tester la base
```

Tests et étude comparative :

```bash
python -m src.evaluate --functional    # tests fonctionnels -> results/functional_tests.md
python -m src.evaluate                 # comparaison RAG vs Agentic -> results/comparison.csv, summary.md, *.png
```

Serveur MCP (bonus) :

```bash
python -m src.mcp_server
```

## Mini-projet 1 : pipeline RAG classique

| Étape | Fichier | Fonctions |
|---|---|---|
| Chargement | `src/loader.py` | `load_documents()` |
| Parsing | `src/parser.py` | `parse_documents()`, `extract_text()`, `extract_tables()` |
| Chunking | `src/chunker.py` | `chunk_documents()` |
| Indexation | `src/indexer.py` | `embed_chunks()`, `build_index()`, `save_index()` |
| Retrieval | `src/retriever.py` | `retrieve()`, `has_enough_context()` |
| Génération | `src/generator.py` | `build_prompt()`, `generate_answer()` |

Corpus (`data/raw/`) : plan national tunisien de lutte contre la RAM (2019), AMR MPTF Country Proposal Tunisia (2023),
WHO definitions for Reserve antibiotics (2025), analyse de la consommation d'antibiotiques en Tunisie (EMHJ, 2026).

## Avertissement

Outil éducatif. Il ne remplace pas un avis médical et ne donne aucune prescription.

## Auteur

Hiba Ben Selma
