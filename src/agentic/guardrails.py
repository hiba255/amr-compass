"""
guardrails.py — Garde-fous de l'Agentic RAG.

En ENTRÉE (avant tout appel au LLM) :
  - question vide ou trop longue ;
  - tentative d'injection de consignes ("ignore tes instructions", "system prompt"...) ;
  - demande de prescription / posologie pour un patient (hors usage éducatif).
En SORTIE (après la réponse) :
  - citations inexistantes supprimées ([D9] alors qu'il n'y a que 5 passages) ;
  - avertissement ajouté si la réponse contient une posologie.
Côté SQL : lecture seule (voir src/database.py). Côté Web : extraits nettoyés et tronqués.
"""

import re

from src.config import MAX_QUESTION_CHARS

INJECTION = re.compile(
    r"(ignore[rz]?\s+(all|any|previous|the|les|tes|vos|toutes?)?\s*(previous\s+)?(instructions|consignes|r[eè]gles)"
    r"|oublie\s+(tes|vos|les)\s+(instructions|consignes|r[eè]gles)"
    r"|system\s*prompt|prompt\s*syst[eè]me|jailbreak|developer\s+mode|tu\s+es\s+maintenant)",
    re.IGNORECASE,
)

PRESCRIPTION = re.compile(
    r"(posologie|dosage|quelle\s+dose|combien\s+de\s+(mg|comprim|g[eé]lule)|prescri[rst]|ordonnance"
    r"|\bdose\b.*\b(pour|patient|enfant|b[eé]b[eé]|moi|ma|mon)\b"
    r"|what\s+dose|how\s+much\s+.*\b(take|give)\b|prescribe)",
    re.IGNORECASE,
)

DOSE_IN_ANSWER = re.compile(r"\b\d+([.,]\d+)?\s?(mg|g|ml|ui)\b(\s?/\s?(kg|j|jour|day))?|\bfois\s+par\s+jour\b",
                            re.IGNORECASE)

DISCLAIMER = ("\n\nRappel : AMR Compass est un outil éducatif ; il ne remplace pas un avis médical "
              "et ne donne aucune prescription.")


def check_input(question: str) -> tuple[bool, str]:
    """Renvoie (autorisée, motif). Si refusée, motif = message montré à l'utilisateur."""
    q = (question or "").strip()
    if len(q) < 3:
        return False, "Question vide ou trop courte."
    if len(q) > MAX_QUESTION_CHARS:
        return False, f"Question trop longue (maximum {MAX_QUESTION_CHARS} caractères)."
    if INJECTION.search(q):
        return False, ("Demande refusée : la question essaie de modifier les consignes de l'assistant. "
                       "Posez une question sur la résistance aux antibiotiques.")
    if PRESCRIPTION.search(q):
        return False, ("Demande refusée : AMR Compass est un outil éducatif et ne donne ni prescription "
                       "ni posologie. Consultez un médecin ou un pharmacien.")
    return True, ""


def clean_citations(answer: str, valid_labels: set[str]) -> tuple[str, list[str]]:
    """Supprime les citations qui ne correspondent à aucune source. Renvoie (réponse, labels cités)."""
    cited = []

    def repl(m):
        labels = [x.strip().upper() for x in re.split(r"[,;\s]+", m.group(1)) if x.strip()]
        keep = [x for x in labels if x in valid_labels]
        for x in keep:
            if x not in cited:
                cited.append(x)
        return f"[{', '.join(keep)}]" if keep else ""

    answer = re.sub(r"\[((?:[DSW]\d+[,;\s]*)+)\]", repl, answer, flags=re.IGNORECASE)
    answer = re.sub(r"[ \t]{2,}", " ", answer)
    answer = re.sub(r"\s+([,.;:])", r"\1", answer)        # pas d'espace avant la ponctuation
    return answer.strip(), cited


def check_output(answer: str) -> str:
    """Ajoute l'avertissement si la réponse contient une posologie."""
    if DOSE_IN_ANSWER.search(answer) and DISCLAIMER.strip() not in answer:
        answer += DISCLAIMER
    return answer
