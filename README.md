# AMR Compass 🧭

**A RAG assistant on antimicrobial resistance (AMR) in Tunisia**, built on official public documents (Tunisian National Action Plan, WHO, EMHJ).
It answers questions **with its sources (document + page + year)** and says when the information is not in the corpus.

> Mini-project — Module *Prompt Engineering & Agentic AI* (5th year, Computer Engineering – Data Science).
> ⚠️ Educational tool for antimicrobial stewardship. Not a prescribing tool.

## Corpus

| Document | Year | Lang | Pages | Source |
|---|---|---|---|---|
| Plan d'action national de lutte contre la RAM en Tunisie 2019-2023 | 2019 | FR | 82 | [WHO NAP library](https://cdn.who.int/media/docs/default-source/antimicrobial-resistance/amr-spc-npm/nap-library/30-aout-2019-version-finale-plan-national-de-lutte-contre-l-antibioresistance.pdf) |
| AMR MPTF Country Proposal – Tunisia | 2023 | EN | 38 | [UN MPTF](https://mptf.undp.org/sites/default/files/documents/tunisia_amr-mptf_full_country_proposal_tunisia_2023_redacted.pdf) |
| WHO definitions for reserve antibiotics (Bull. WHO) | 2025 | EN | 8 | [WHO Bulletin](https://cdn.who.int/media/docs/default-source/bulletin/online-first/blt.25.293893.pdf) |
| Seven-year analysis of national antibiotic consumption in Tunisia (EMHJ) | 2026 | EN | 8 | [EMHJ](https://applications.emro.who.int/EMHJ/V32/05/1020-3397-2026-3205-270-277-eng.pdf) |

## Pipeline

| Step | File | Function(s) |
|---|---|---|
| 1. Loading | `src/loader.py` | `load_documents()` |
| 2. Parsing & preprocessing | `src/parser.py` | `extract_text()`, `extract_tables()`, `clean_text()`, `is_garbled()` |
| 3. Chunking & metadata | `src/chunker.py` | *(coming)* |
| 4. Embeddings & indexing | `src/indexer.py` | *(coming)* |
| 5. Retrieval | `src/retriever.py` | *(coming)* |
| 6. Prompt & generation | `src/generator.py` | *(coming)* |

## Installation

Requires **Python 3.10+**.

```bash
git clone https://github.com/hiba255/amr-compass.git
cd amr-compass
python -m venv .venv
# Windows : .venv\Scripts\activate   |   Linux/Mac : source .venv/bin/activate
pip install -r requirements.txt
```

## Run the steps

```bash
python -m src.loader    # step 1: list loaded documents
python -m src.parser    # step 2: extract text + tables -> data/processed/blocks.jsonl
```
