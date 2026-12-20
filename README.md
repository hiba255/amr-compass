# AMR Compass

Local RAG assistant on antimicrobial resistance (AMR) in Tunisia. It answers questions in French or English using only four official documents, and cites the document, the year and the page for each answer.

Mini-project for the Prompt Engineering & Agentic AI module, 2026.

## Stack

- Parsing: pdfplumber (text, tables, two-column layout)
- Chunking: LangChain RecursiveCharacterTextSplitter (1000 characters, overlap 150)
- Embeddings: EmbeddingGemma via Ollama (768 dimensions)
- Vector store: FAISS IndexFlatIP (cosine similarity)
- Retrieval: Top-5, minimum score 0.50
- LLM: MedGemma 4B via Ollama (fallback: Gemma 3 4B)
- Interface: FastAPI + React

Everything runs locally. No API key is needed and no data is sent outside the computer.

## Corpus

| Document | Year | Pages |
|---|---|---|
| National Action Plan against AMR in Tunisia 2019-2023 | 2019 | 82 |
| AMR MPTF Country Proposal - Tunisia | 2023 | 38 |
| WHO definitions for Reserve antibiotics (WHO Bulletin) | 2025 | 8 |
| Seven-year analysis of national antibiotic consumption in Tunisia (EMHJ) | 2026 | 8 |

The PDFs are in `data/raw/`.

## Installation

Requirements: Python 3.11+ and [Ollama](https://ollama.com).

```bash
ollama pull embeddinggemma
ollama pull medgemma:4b

git clone https://github.com/hiba255/amr-compass.git
cd amr-compass
python -m venv .venv
.venv\Scripts\activate        # Windows (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
```

## Usage

Build the index (once):

```bash
python -m src.parser
python -m src.chunker
python -m src.indexer
```

Run the web interface, then open http://127.0.0.1:8000:

```bash
python -m src.api
```

Or use the command line:

```bash
python -m src.retriever "your question"
python -m src.generator "your question"
```

## Project structure

| Step | File | Functions |
|---|---|---|
| Loading | `src/loader.py` | `load_documents()` |
| Parsing | `src/parser.py` | `parse_documents()`, `extract_text()`, `extract_tables()` |
| Chunking | `src/chunker.py` | `chunk_documents()` |
| Indexing | `src/indexer.py` | `embed_chunks()`, `build_index()`, `save_index()` |
| Retrieval | `src/retriever.py` | `retrieve()`, `has_enough_context()` |
| Generation | `src/generator.py` | `build_prompt()`, `generate_answer()` |
| API | `src/api.py` | `ask()` |
| Interface | `web/index.html` | React |

Settings are in `src/config.py`.

## Disclaimer

It does not replace medical advice and gives no prescription.

## Author

Hiba Ben Selma
