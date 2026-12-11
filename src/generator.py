"""
generator.py — ÉTAPES 7 et 8 du pipeline RAG : Context Augmentation + Answer Generation.

Rôle :
  1. build_prompt()    : construire le prompt = consignes + chunks numérotés [1]..[k] + question ;
  2. generate_answer() : appeler le LLM (MedGemma, en local via Ollama) et renvoyer
                         la réponse + les sources réellement citées.

Deux protections contre les réponses inventées (Q14 de la fiche) :
  - AVANT le LLM : si le meilleur chunk a un score trop faible (retriever.has_enough_context),
    on ne l'appelle même pas et on répond "Information insuffisante" ;
  - DANS le prompt : le LLM a l'ordre de répondre uniquement avec le contexte fourni,
    et d'écrire la même phrase s'il n'y trouve pas la réponse.

Utilisation :
    python -m src.generator "Quel est le taux de résistance de K. pneumoniae aux carbapénèmes ?"
"""

import argparse
import re
import textwrap
import time

import ollama

from src.config import INSUFFICIENT_MSG, KEEP_ALIVE, LLM_MODEL, LLM_OPTIONS, TOP_K
from src.retriever import format_source, has_enough_context, retrieve

# Consignes données au LLM (le "system prompt").
SYSTEM_PROMPT = f"""Tu es AMR Compass, un assistant documentaire sur la résistance aux antimicrobiens (RAM) en Tunisie.
Règles obligatoires :
1. Réponds UNIQUEMENT à partir du CONTEXTE fourni. N'utilise pas tes connaissances personnelles.
2. Après chaque information, cite sa source avec son numéro entre crochets, par exemple [1] ou [2][3].
3. Quand tu donnes un chiffre, précise son année et le document dont il vient.
   Si deux sources de dates différentes donnent des chiffres différents, présente les deux avec leur année.
4. Si le CONTEXTE ne contient pas la réponse, écris exactement : "{INSUFFICIENT_MSG}"
5. Réponds dans la langue de la QUESTION, de façon claire et concise (5 phrases maximum).
6. Tu es un outil éducatif : ne donne jamais de prescription ni de posologie pour un patient."""

# Gabarit du message utilisateur : chunks numérotés + question.
USER_TEMPLATE = """CONTEXTE :
{context}

QUESTION : {question}

RÉPONSE (avec citations [n]) :"""


def build_prompt(question: str, chunks: list[dict]) -> list[dict]:
    """Construit les messages envoyés au LLM.

    Chaque chunk est numéroté [1]..[k] et précédé de sa source (document, année, page),
    pour que le LLM puisse citer et dater ses informations.
    """
    context = "\n\n".join(
        f"[{i}] (Source : {format_source(c)} | {c['type']})\n{c['content']}"
        for i, c in enumerate(chunks, start=1)
    )
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": USER_TEMPLATE.format(context=context, question=question)},
    ]


def cited_sources(answer: str, chunks: list[dict]) -> list[dict]:
    """Retrouve les chunks réellement cités dans la réponse ([1], [3]...).

    Les numéros qui ne correspondent à aucun chunk (source inventée) sont ignorés.
    """
    numbers = sorted({int(n) for n in re.findall(r"\[(\d+)\]", answer)})
    return [chunks[n - 1] for n in numbers if 1 <= n <= len(chunks)]


def generate_answer(question: str, k: int = TOP_K, model: str = LLM_MODEL) -> dict:
    """Pipeline complet : retrieval -> (contrôle) -> prompt -> LLM -> réponse + sources.

    Retourne {question, answer, sources, chunks, insufficient, seconds}.
    """
    t0 = time.time()
    chunks = retrieve(question, k)

    # Protection n°1 : pas assez de contexte pertinent -> on n'appelle pas le LLM
    if not has_enough_context(chunks):
        return {"question": question, "answer": INSUFFICIENT_MSG, "sources": [],
                "chunks": chunks, "insufficient": True, "seconds": time.time() - t0}

    response = ollama.chat(model=model, messages=build_prompt(question, chunks),
                           options=LLM_OPTIONS, keep_alive=KEEP_ALIVE)
    answer = response["message"]["content"].strip()

    insufficient = INSUFFICIENT_MSG.split(":")[0] in answer   # le LLM a lui-même refusé
    sources = [] if insufficient else cited_sources(answer, chunks)
    return {"question": question, "answer": answer, "sources": sources,
            "chunks": chunks, "insufficient": insufficient, "seconds": time.time() - t0}


def print_answer(result: dict) -> None:
    """Affichage de vérification (capture section 5 : question + réponse + sources)."""
    print(f"Question : {result['question']}")
    print(f"Modèle   : {LLM_MODEL} (Ollama, local) | temps : {result['seconds']:.0f} s\n")
    print("Réponse :")
    print(textwrap.fill(result["answer"], width=100))
    print("\nSources citées :")
    if result["sources"]:
        for c in result["sources"]:
            n = result["chunks"].index(c) + 1
            print(f"  [{n}] {format_source(c)} — {c['doc_id']}")
    else:
        print("  Aucune (aucune source inventée)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Poser une question au RAG (étapes 5 à 8)")
    parser.add_argument("question", nargs="?",
                        default="Quel est le taux de résistance de Klebsiella pneumoniae aux carbapénèmes en Tunisie ?")
    parser.add_argument("-k", type=int, default=TOP_K)
    parser.add_argument("--model", default=LLM_MODEL, help="ex. gemma3:4b si MedGemma n'est pas installé")
    args = parser.parse_args()

    print_answer(generate_answer(args.question, args.k, args.model))