"""
indexer.py — ÉTAPE 4 du pipeline RAG : Embeddings + Indexing & Storage.

Rôle :
  1. embed_chunks()  : transformer chaque chunk en vecteur de 768 nombres (son "sens"),
                       avec le modèle EmbeddingGemma servi en local par Ollama ;
  2. build_index()   : ranger ces vecteurs dans un index FAISS (le vector store) ;
  3. save_index()    : sauvegarder l'index + les métadonnées sur le disque.

Pourquoi FAISS ?
  - léger (une seule bibliothèque + numpy), rapide, très utilisé en production ;
  - avec ~600 vecteurs, on peut faire une recherche EXACTE (IndexFlatIP) : on compare
    la question à TOUS les chunks, sans approximation, en quelques millisecondes.

FAISS ne stocke que des vecteurs. Les métadonnées (texte, document, page, année...)
sont sauvegardées à côté, dans metadata.jsonl, DANS LE MÊME ORDRE :
le vecteur n°i de l'index correspond à la ligne n°i de metadata.jsonl.
"""

import json
import time

import faiss
import numpy as np
import ollama

from src.config import (DOC_PREFIX, EMBED_BATCH_SIZE, EMBED_DIM, EMBED_MODEL, INDEX_PATH,
                        METADATA_PATH, PROCESSED_DIR, VECTOR_DIR)


def embed_texts(texts: list[str]) -> np.ndarray:
    """Envoie des textes à Ollama et récupère leurs vecteurs (float32)."""
    response = ollama.embed(model=EMBED_MODEL, input=texts)
    return np.array(response["embeddings"], dtype="float32")


def embed_chunks(chunks: list[dict]) -> np.ndarray:
    """Calcule l'embedding de chaque chunk, par paquets (batches).

    Chaque texte reçoit le préfixe "document" d'EmbeddingGemma :
    "title: <titre du document> | text: <contenu du chunk>"
    Le titre aide le modèle à situer le chunk (ex. plan national vs article).
    """
    vectors = []
    for start in range(0, len(chunks), EMBED_BATCH_SIZE):
        batch = chunks[start:start + EMBED_BATCH_SIZE]
        texts = [DOC_PREFIX.format(title=c["title"]) + c["content"] for c in batch]
        vectors.append(embed_texts(texts))
        done = min(start + EMBED_BATCH_SIZE, len(chunks))
        print(f"\r  Embeddings : {done}/{len(chunks)} chunks", end="", flush=True)
    print()
    return np.vstack(vectors)


def build_index(vectors: np.ndarray) -> faiss.Index:
    """Crée l'index FAISS.

    - normalize_L2 : chaque vecteur est ramené à une longueur de 1 ;
    - IndexFlatIP  : recherche exacte par produit scalaire ("Inner Product").
    Sur des vecteurs de longueur 1, produit scalaire = similarité cosinus
    (1 = même sens, 0 = aucun rapport).
    """
    faiss.normalize_L2(vectors)
    index = faiss.IndexFlatIP(vectors.shape[1])
    index.add(vectors)
    return index


def save_index(index: faiss.Index, chunks: list[dict]) -> None:
    """Sauvegarde l'index FAISS et les métadonnées alignées."""
    VECTOR_DIR.mkdir(parents=True, exist_ok=True)
    faiss.write_index(index, str(INDEX_PATH))
    with open(METADATA_PATH, "w", encoding="utf-8") as f:
        for c in chunks:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")


def load_index() -> tuple[faiss.Index, list[dict]]:
    """Recharge l'index et les métadonnées (utilisé par retriever.py)."""
    index = faiss.read_index(str(INDEX_PATH))
    with open(METADATA_PATH, encoding="utf-8") as f:
        chunks = [json.loads(line) for line in f]
    return index, chunks


if __name__ == "__main__":
    with open(PROCESSED_DIR / "chunks.jsonl", encoding="utf-8") as f:
        chunks = [json.loads(line) for line in f]
    print(f"{len(chunks)} chunks chargés depuis data/processed/chunks.jsonl")
    print(f"Modèle d'embedding : {EMBED_MODEL} (via Ollama)")

    t0 = time.time()
    vectors = embed_chunks(chunks)
    print(f"  Durée : {time.time() - t0:.0f} s")

    assert vectors.shape[1] == EMBED_DIM, f"Dimension inattendue : {vectors.shape[1]}"
    index = build_index(vectors)
    save_index(index, chunks)

    # Affichage de vérification (Q9/Q10 + capture section 4 de la fiche-réponse)
    print("\n--- Résumé de l'indexation ---")
    print(f"Modèle d'embedding        : {EMBED_MODEL}")
    print(f"Dimension des vecteurs    : {vectors.shape[1]}")
    print(f"Vector store              : FAISS ({type(index).__name__}, recherche exacte, similarité cosinus)")
    print(f"Nombre de vecteurs indexés: {index.ntotal}")
    print(f"Fichiers sauvegardés      : {INDEX_PATH.relative_to(VECTOR_DIR.parent)} + "
          f"{METADATA_PATH.relative_to(VECTOR_DIR.parent)}")
    print(f"Exemple — début du vecteur n°0 ({chunks[0]['chunk_id']}) : "
          f"{[round(float(x), 4) for x in vectors[0][:6]]} ...")