"""
retriever.py — ÉTAPE 5 du pipeline RAG : Retrieval.

Rôle : pour une question, retrouver les Top-k chunks les plus proches par le sens.
  1. embed_query() : transformer la question en vecteur, avec le MÊME modèle que les
                     chunks (EmbeddingGemma), et le préfixe "question" recommandé ;
  2. retrieve()    : comparer ce vecteur aux 589 vecteurs de l'index FAISS et renvoyer
                     les k plus proches, avec leurs métadonnées et leur score ;
  3. has_enough_context() : décider si le meilleur score est assez élevé pour répondre.

Méthode : recherche sémantique dense, similarité cosinus, recherche exacte (IndexFlatIP).

Utilisation en ligne de commande :
    python -m src.retriever "Quel est le taux de résistance de K. pneumoniae aux carbapénèmes ?"
"""

import argparse
import textwrap

import faiss

from src.config import MIN_SCORE, QUERY_PREFIX, TOP_K
from src.indexer import embed_texts, load_index

# L'index est chargé une seule fois puis gardé en mémoire (plus rapide pour l'interface).
_INDEX = None
_CHUNKS = None


def _get_index():
    global _INDEX, _CHUNKS
    if _INDEX is None:
        _INDEX, _CHUNKS = load_index()
    return _INDEX, _CHUNKS


def embed_query(question: str):
    """Vectorise la question (préfixe "requête" d'EmbeddingGemma + normalisation)."""
    vector = embed_texts([QUERY_PREFIX + question])
    faiss.normalize_L2(vector)   # même normalisation que les chunks -> score = cosinus
    return vector


def retrieve(question: str, k: int = TOP_K) -> list[dict]:
    """Renvoie les k chunks les plus proches de la question.

    Chaque résultat = le chunk (texte + métadonnées) + "score" (cosinus) + "rank".
    """
    index, chunks = _get_index()
    scores, ids = index.search(embed_query(question), k)
    results = []
    for rank, (score, i) in enumerate(zip(scores[0], ids[0]), start=1):
        if i == -1:          # FAISS renvoie -1 s'il y a moins de k vecteurs
            continue
        results.append({**chunks[i], "score": float(score), "rank": rank})
    return results


def has_enough_context(results: list[dict], min_score: float = MIN_SCORE) -> bool:
    """Le corpus contient-il probablement la réponse ?

    Si même le meilleur chunk est peu similaire à la question, on ne génère pas
    de réponse : on signale l'insuffisance d'information.
    """
    return bool(results) and results[0]["score"] >= min_score


def format_source(chunk: dict) -> str:
    """Source lisible, ex. "Plan d'action national ... (2019), p. 78"."""
    return f"{chunk['title']} ({chunk['year']}), p. {chunk['page']}"


def print_results(question: str, results: list[dict]) -> None:
    """Affichage de vérification (capture section 5 : question + Top-k + sources)."""
    print(f"Question : {question}")
    print(f"Méthode  : recherche sémantique (EmbeddingGemma + FAISS IndexFlatIP, cosinus) | Top-k = {len(results)}")
    verdict = "OUI" if has_enough_context(results) else "NON -> information insuffisante"
    print(f"Meilleur score = {results[0]['score']:.3f} | seuil = {MIN_SCORE} | contexte suffisant : {verdict}\n")
    for r in results:
        print(f"#{r['rank']}  score={r['score']:.3f}  [{r['doc_id']} | {r['year']} | p.{r['page']} | {r['type']}]")
        snippet = r["content"][:350] + ("..." if len(r["content"]) > 350 else "")
        print(textwrap.indent(textwrap.fill(snippet, width=96), "    "))
        print()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Tester le retrieval (étape 5)")
    parser.add_argument("question", nargs="?",
                        default="Quel est le taux de résistance de Klebsiella pneumoniae aux carbapénèmes en Tunisie ?")
    parser.add_argument("-k", type=int, default=TOP_K, help="nombre de chunks à récupérer")
    args = parser.parse_args()

    print_results(args.question, retrieve(args.question, args.k))