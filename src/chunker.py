"""
chunker.py — ÉTAPE 3 du pipeline RAG : Chunking & Metadata.

Rôle : découper les blocs produits par parser.py en "chunks" (morceaux) de taille
adaptée à la recherche, et coller à chaque chunk ses métadonnées
(document, titre, année, langue, page, type texte/tableau, URL, identifiant).

Deux stratégies selon le type de bloc :
  - texte   : découpage récursif (paragraphe -> phrase -> mot) avec chevauchement ;
  - tableau : 1 ligne de tableau = 1 chunk (on ne coupe pas une ligne, sinon un chiffre
              serait séparé de son indicateur). Si une ligne est vraiment trop longue,
              on la coupe, mais on recopie le rappel des colonnes au début de chaque morceau.
"""

import json
import re
import textwrap

from langchain_text_splitters import RecursiveCharacterTextSplitter

from src.config import CHUNK_OVERLAP, CHUNK_SIZE, MIN_CHUNK_CHARS, PROCESSED_DIR, TABLE_MAX_SIZE

# Le découpeur essaie d'abord de couper entre paragraphes, puis entre phrases, puis entre mots.
SEPARATORS = ["\n\n", "\n", ". ", "; ", ", ", " ", ""]


def _make_splitter(size: int, overlap: int) -> RecursiveCharacterTextSplitter:
    return RecursiveCharacterTextSplitter(
        chunk_size=size,
        chunk_overlap=overlap,
        separators=SEPARATORS,
        length_function=len,   # unité = caractères
    )


def _split_table_row(content: str) -> list[str]:
    """Découpe une ligne de tableau trop longue en gardant le rappel des colonnes."""
    if len(content) <= TABLE_MAX_SIZE:
        return [content]
    # Le préfixe = "(Colonnes : ...)" et/ou "[section]" au début de la ligne
    match = re.match(r"^((?:\([^)]*\)\s*)?(?:\[[^\]]*\]\s*)?)", content)
    prefix = match.group(1) if match else ""
    body = content[len(prefix):]
    splitter = _make_splitter(TABLE_MAX_SIZE - len(prefix), CHUNK_OVERLAP)
    return [prefix + piece for piece in splitter.split_text(body)]


def chunk_documents(blocks: list[dict], save: bool = True) -> list[dict]:
    """Transforme les blocs (texte + lignes de tableau) en chunks avec métadonnées.

    Chaque chunk = {chunk_id, doc_id, title, year, lang, page, type, url, n_chars, content}
    """
    text_splitter = _make_splitter(CHUNK_SIZE, CHUNK_OVERLAP)
    chunks = []
    counters = {}  # numéro de chunk par (document, page) pour un identifiant lisible

    for block in blocks:
        if block["type"] == "text":
            pieces = text_splitter.split_text(block["content"])
        else:
            pieces = _split_table_row(block["content"])

        for piece in pieces:
            if len(piece.strip()) < MIN_CHUNK_CHARS:   # bruit : on ne l'indexe pas
                continue
            key = (block["doc_id"], block["page"])
            counters[key] = counters.get(key, 0) + 1
            chunks.append({
                # Identifiant unique et lisible, ex. "PAN_TN_2019_p078_c02"
                "chunk_id": f"{block['doc_id']}_p{block['page']:03d}_c{counters[key]:02d}",
                "doc_id": block["doc_id"],
                "title": block["title"],
                "year": block["year"],
                "lang": block["lang"],
                "page": block["page"],
                "type": block["type"],
                "url": block["url"],
                "n_chars": len(piece),
                "content": piece,
            })

    if save:
        PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
        out = PROCESSED_DIR / "chunks.jsonl"
        with open(out, "w", encoding="utf-8") as f:
            for c in chunks:
                f.write(json.dumps(c, ensure_ascii=False) + "\n")
    return chunks


def print_summary(chunks: list[dict]) -> None:
    """Affichage de vérification (Q7 + capture section 3 de la fiche-réponse)."""
    print(f"Paramètres : chunk_size={CHUNK_SIZE} | chunk_overlap={CHUNK_OVERLAP} | "
          f"unité = caractères | lignes de tableau gardées entières jusqu'à {TABLE_MAX_SIZE}")
    print(f"Nombre total de chunks : {len(chunks)}\n")

    print(f"{'doc_id':<18} {'texte':>6} {'tableau':>8} {'total':>6}")
    print("-" * 42)
    for doc_id in dict.fromkeys(c["doc_id"] for c in chunks):
        n_text = sum(c["doc_id"] == doc_id and c["type"] == "text" for c in chunks)
        n_tab = sum(c["doc_id"] == doc_id and c["type"] == "table" for c in chunks)
        print(f"{doc_id:<18} {n_text:>6} {n_tab:>8} {n_text + n_tab:>6}")

    sizes = sorted(c["n_chars"] for c in chunks)
    print(f"\nTaille des chunks (caractères) : min={sizes[0]} | médiane={sizes[len(sizes) // 2]} | max={sizes[-1]}")


def print_examples(chunks: list[dict], ids: list[str]) -> None:
    """Affiche quelques chunks réels avec leurs métadonnées."""
    for cid in ids:
        c = next(x for x in chunks if x["chunk_id"] == cid)
        print(f"\n--- CHUNK {c['chunk_id']} ---")
        meta = {k: c[k] for k in ("doc_id", "year", "lang", "page", "type", "n_chars")}
        print("Métadonnées :", meta)
        print("Contenu :")
        print(textwrap.fill(c["content"], width=100))


if __name__ == "__main__":
    # On relit les blocs produits par l'étape 2 (pas besoin de relire les PDF)
    blocks_path = PROCESSED_DIR / "blocks.jsonl"
    with open(blocks_path, encoding="utf-8") as f:
        blocks = [json.loads(line) for line in f]

    chunks = chunk_documents(blocks)
    print_summary(chunks)

    # 2 exemples réels : un chunk de texte (EMHJ) et un chunk de tableau (plan national)
    example_text = next(c["chunk_id"] for c in chunks
                        if c["doc_id"] == "EMHJ_TN_2026" and c["type"] == "text" and "78% in 2016" in c["content"])
    example_table = next(c["chunk_id"] for c in chunks if c["type"] == "table" and "60,9" in c["content"])
    print_examples(chunks, [example_text, example_table])