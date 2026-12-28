"""
api.py — Serveur web d'AMR Compass (FastAPI).

Rôle : exposer le pipeline RAG à l'interface React (dossier web/).
  - GET  /             -> la page web (web/index.html)
  - POST /api/ask      -> pose une question : réponse + sources + chunks (mode diagnostic)
  - POST /api/agent    -> Agentic RAG multi-sources (mini-projet 2) : réponse + sources + trace
  - POST /api/agent/reset -> efface la mémoire d'une conversation
  - GET  /api/info     -> infos système (modèles, nombre de vecteurs, seuil)
  - GET  /corpus/...   -> les PDF du corpus (pour ouvrir une source à la bonne page)

Pourquoi séparer serveur (Python) et interface (React) ?
Le RAG reste 100 % Python (exigence du cahier des charges). L'interface ne fait
qu'afficher : on pourrait la remplacer (application mobile, intégration au logiciel
d'un laboratoire...) sans toucher au pipeline.

Lancement :
    python -m src.api        puis ouvrir http://127.0.0.1:8000
"""

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from src.config import CORPUS, EMBED_MODEL, MIN_SCORE, RAW_DIR, ROOT_DIR, TOP_K
from src.agentic.graph import GRAPH, run_agent
from src.generator import generate_answer, resolve_model
from src.retriever import _get_index, format_source

WEB_DIR = ROOT_DIR / "web"
PDF_FILES = {d["doc_id"]: d["file"] for d in CORPUS}   # doc_id -> nom du PDF

app = FastAPI(title="AMR Compass API", description="Assistant RAG sur l'antibiorésistance en Tunisie")
app.mount("/vendor", StaticFiles(directory=WEB_DIR / "vendor"), name="vendor")
app.mount("/corpus", StaticFiles(directory=RAW_DIR), name="corpus")


class Question(BaseModel):
    question: str = Field(..., min_length=3, max_length=500)
    k: int = Field(TOP_K, ge=1, le=10)


def _chunk_view(c: dict, n: int) -> dict:
    """Ce que l'interface affiche pour un chunk."""
    return {
        "n": n, "chunk_id": c["chunk_id"], "doc_id": c["doc_id"], "title": c["title"],
        "year": c["year"], "page": c["page"], "type": c["type"], "score": round(c["score"], 3),
        "content": c["content"], "source": format_source(c),
        "pdf": f"/corpus/{PDF_FILES[c['doc_id']]}#page={c['page']}" if c["doc_id"] in PDF_FILES else None,
    }


@app.get("/")
def home():
    return FileResponse(WEB_DIR / "index.html")


@app.get("/api/info")
def info():
    index, _ = _get_index()
    return {"embed_model": EMBED_MODEL, "llm_model": resolve_model(),
            "n_vectors": index.ntotal, "top_k": TOP_K, "min_score": MIN_SCORE}


@app.post("/api/ask")
def ask(q: Question):
    try:
        result = generate_answer(q.question.strip(), q.k)
    except Exception as exc:   # ex. Ollama arrêté ou modèle absent
        raise HTTPException(status_code=503, detail=f"Erreur du modèle (Ollama lancé ?) : {exc}")

    chunks = [_chunk_view(c, i) for i, c in enumerate(result["chunks"], start=1)]
    cited = {s["chunk_id"] for s in result["sources"]}
    return {
        "question": result["question"],
        "answer": result["answer"],
        "insufficient": result["insufficient"],
        "seconds": round(result["seconds"], 1),
        "best_score": chunks[0]["score"] if chunks else None,
        "min_score": MIN_SCORE,
        "model": result["model"],
        "sources": [c for c in chunks if c["chunk_id"] in cited],
        "chunks": chunks,   # mode diagnostic : les Top-k récupérés, cités ou non
    }


class AgentQuestion(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)   # le garde-fou d'entrée vérifie la longueur
    thread_id: str = Field(..., min_length=1, max_length=100)    # identifiant de conversation (mémoire)


@app.post("/api/agent")
def agent(q: AgentQuestion):
    try:
        result = run_agent(q.question, q.thread_id)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Erreur de l'agent (Ollama lancé ?) : {exc}")
    for s in result["sources"]:
        if s["type"] == "doc" and s["doc_id"] in PDF_FILES:
            s["pdf"] = f"/corpus/{PDF_FILES[s['doc_id']]}#page={s['page']}"
    return result


@app.post("/api/agent/reset")
def agent_reset(q: dict):
    """Efface la mémoire conversationnelle d'un thread."""
    tid = str(q.get("thread_id", ""))
    try:
        GRAPH.checkpointer.delete_thread(tid)
    except Exception:
        pass
    return {"ok": True}


if __name__ == "__main__":
    import uvicorn
    print("AMR Compass -> http://127.0.0.1:8000")
    uvicorn.run(app, host="127.0.0.1", port=8000)
