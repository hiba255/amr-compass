"""
loader.py — ÉTAPE 1 du pipeline RAG : Loading (chargement des documents).

Rôle : vérifier que chaque PDF du catalogue existe, l'ouvrir et retourner
une liste de documents avec leurs métadonnées (titre, année, langue, URL, nb de pages).
On n'extrait PAS encore le texte ici : c'est le travail de parser.py.
"""

import pdfplumber

from src.config import CORPUS, RAW_DIR


def load_documents() -> list[dict]:
    """Charge les PDF déclarés dans config.CORPUS.

    Retourne une liste de dictionnaires :
    {doc_id, file, path, title, publisher, year, lang, url, n_pages}
    """
    documents = []
    for entry in CORPUS:
        path = RAW_DIR / entry["file"]

        # 1) Le fichier existe-t-il ? Sinon on arrête avec un message clair.
        if not path.exists():
            raise FileNotFoundError(
                f"Document manquant : {path}. Télécharger depuis : {entry['url']}"
            )

        # 2) On ouvre le PDF uniquement pour compter les pages (ouverture rapide).
        with pdfplumber.open(path) as pdf:
            n_pages = len(pdf.pages)

        # 3) On garde toutes les métadonnées du catalogue + le chemin et le nb de pages.
        documents.append({**entry, "path": path, "n_pages": n_pages})

    return documents


if __name__ == "__main__":
    # Affichage de vérification (capture Q2 de la fiche-réponse).
    docs = load_documents()
    print(f"{len(docs)} documents chargés\n")
    print(f"{'doc_id':<18} {'année':<6} {'langue':<7} {'pages':<6} fichier")
    print("-" * 75)
    for d in docs:
        print(f"{d['doc_id']:<18} {d['year']:<6} {d['lang']:<7} {d['n_pages']:<6} {d['file']}")
    print(f"\nTotal : {sum(d['n_pages'] for d in docs)} pages")
