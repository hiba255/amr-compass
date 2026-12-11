"""
parser.py — ÉTAPE 2 du pipeline RAG : Parsing & Preprocessing.

Rôle : transformer chaque PDF en "blocs" propres, prêts à être découpés en chunks.
Deux types de blocs :
  - type="text"  : le texte normal d'une page (hors tableaux), nettoyé ;
  - type="table" : UNE ligne de tableau, avec le rappel des colonnes et ses cellules dans l'ordre.

Pourquoi traiter les tableaux à part ?
Si on lit un tableau comme du texte normal, les colonnes se mélangent et on perd
le lien entre un chiffre et ce qu'il mesure. En gardant chaque ligne entière,
un chiffre reste avec son activité et son indicateur.
"""

import json
import re
import textwrap

import pdfplumber

from src.config import GARBLED_THRESHOLD, PROCESSED_DIR

# Mots outils très fréquents en français et en anglais : un texte lisible en contient beaucoup.
STOPWORDS = {
    "le", "la", "les", "de", "des", "du", "et", "en", "un", "une", "à", "au", "aux",
    "pour", "dans", "sur", "par", "est", "the", "of", "and", "to", "in", "a", "is",
    "for", "on", "with", "by", "are", "as", "that",
}

# En-têtes / pieds de page répétés à supprimer (ils polluent les chunks).
NOISE_PATTERNS = [
    r"^\s*\d+\s*\|\s*P\s*a\s*g\s*e\s*$",                         # "12 | P a g e"
    r"^\s*Partie (I|II|III)\s*:.*$",                             # "Partie II: Plan Opérationnel"
    r"^\s*\d{3}\s*$",                                            # numéros de page EMHJ "271"
    r"^\s*Research article EMHJ.*$",                             # en-tête EMHJ
    r"^\s*Research article\s*$",                                # en-tête EMHJ (lu en 2 colonnes)
    r"^\s*EMHJ – Vol\..*$",
    r"^\s*Publication: Bulletin of the World Health Organization.*$",
    r"^\s*Article ID: BLT\.25\.293893\s*$",
    r"^\s*\d+ of \d+\s*$",                                       # "3 of 8"
    r"^\s*Veronica Zanichelli et al\.\s*$",
    r"^\s*WHO definitions for reserve antibiotics\s*$",
    r"^\s*This online first version has been peer-reviewed.*$",
    r"^\s*but not formatted and finalized with corrections.*$",
]
NOISE_RE = [re.compile(p) for p in NOISE_PATTERNS]

# Règle "vrai tableau" : au moins 3 colonnes non vides et 2 lignes.
# En dessous, c'est souvent un simple cadre décoratif ou une grille de graphique.
MIN_TABLE_COLS = 3
MIN_TABLE_ROWS = 2

# Lecture en 2 colonnes : écart minimal (en points) entre la colonne gauche et la droite.
MIN_COLUMN_GAP = 15


# ---------------------------------------------------------------------------
# 1) Contrôle qualité
# ---------------------------------------------------------------------------
def is_garbled(text: str) -> bool:
    """Détecte un texte illisible (police mal encodée).

    Idée : dans un texte normal, une bonne part des mots sont des mots outils
    (le, de, the, of...). Dans un texte cassé ("3/$1 '¶$&7,21"), presque aucun.
    """
    words = re.findall(r"[A-Za-zÀ-ÿ]+", text.lower())
    if len(words) < 20:          # trop peu de mots pour juger (page de titre, figure)
        return False
    ratio = sum(w in STOPWORDS for w in words) / len(words)
    return ratio < GARBLED_THRESHOLD


# ---------------------------------------------------------------------------
# 2) Nettoyage du texte
# ---------------------------------------------------------------------------
def clean_text(text: str) -> str:
    """Nettoie le texte brut d'une page."""
    lines = []
    for line in text.splitlines():
        if any(rx.match(line) for rx in NOISE_RE):   # supprime en-têtes / pieds de page
            continue
        lines.append(line.strip())
    text = "\n".join(lines)

    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)      # recolle les mots coupés "antibio-\ntique"
    text = re.sub(r"(?<![.:;!?])\n(?!\n)", " ", text)  # recolle les lignes d'une même phrase
    text = re.sub(r"[ \t]+", " ", text)               # espaces multiples -> un espace
    text = re.sub(r"\n{3,}", "\n\n", text)            # lignes vides multiples -> une
    return text.strip()


def _clean_cell(cell) -> str:
    """Nettoie une cellule de tableau (None -> "", retours à la ligne -> espace)."""
    if cell is None:
        return ""
    cell = re.sub(r"(\w)-\n(\w)", r"\1\2", cell)
    return re.sub(r"\s+", " ", cell).strip()


# ---------------------------------------------------------------------------
# 3) Extraction des tableaux
# ---------------------------------------------------------------------------
def _drop_empty_columns(rows: list[list[str]]) -> list[list[str]]:
    """Supprime les colonnes vides partout (fréquentes avec les cellules fusionnées)."""
    if not rows:
        return rows
    n_cols = max(len(r) for r in rows)
    rows = [r + [""] * (n_cols - len(r)) for r in rows]
    keep = [j for j in range(n_cols) if any(r[j] for r in rows)]
    return [[r[j] for j in keep] for r in rows]


def _is_short_label_row(row: list[str], min_filled: int = 1) -> bool:
    """Ligne de libellés : cellules courtes, sans numéro d'activité (ex. "1.1.1.")."""
    filled = [c for c in row if c]
    if len(filled) < min_filled:
        return False
    no_numbering = not any(re.match(r"^\d+(\.\d+)+", c) for c in filled)
    short = all(len(c) <= 40 for c in filled)
    return no_numbering and short


def _looks_like_header(row: list[str]) -> bool:
    """En-tête de tableau = au moins 3 libellés courts sur la même ligne."""
    return _is_short_label_row(row, min_filled=MIN_TABLE_COLS)


def extract_tables(page, previous_header: str):
    """Extrait les vrais tableaux d'une page.

    Retourne (lignes_textuelles, boîtes_des_tableaux, en_tête_courant).
    - lignes_textuelles : une phrase par ligne de tableau, cellules dans l'ordre ;
    - boîtes : zones de la page occupées par ces tableaux (pour ne pas les relire comme texte) ;
    - en_tête_courant : reporté sur les pages suivantes (tableau qui continue).

    Choix : on n'associe PAS chaque valeur à un nom de colonne par position, car ces PDF
    ont des cellules fusionnées et un nombre de colonnes variable -> risque d'étiquette fausse.
    On rappelle la liste des colonnes une fois, et la ligne garde ses cellules dans l'ordre.
    """
    rows_as_text, bboxes = [], []
    header = previous_header

    for table in page.find_tables():
        rows = [[_clean_cell(c) for c in row] for row in table.extract()]
        rows = _drop_empty_columns(rows)
        rows = [r for r in rows if any(r)]
        if not rows or len(rows[0]) < MIN_TABLE_COLS or len(rows) < MIN_TABLE_ROWS:
            continue  # pas un vrai tableau -> son texte reste dans le texte normal

        bboxes.append(table.bbox)

        section = ""  # titre de section ("Axe 1: ...") repris dans les lignes suivantes
        i = 0
        while i < len(rows):
            row = rows[i]
            filled = [c for c in row if c]

            # En-tête (cherché dans les 3 premières lignes du tableau)
            if i <= 3 and _looks_like_header(row):
                cells = list(row)
                # En-tête sur 2 lignes ("Entités" / "responsables") : on fusionne colonne par colonne
                if i + 1 < len(rows) and _is_short_label_row(rows[i + 1]) and len(rows[i + 1]) == len(cells):
                    cells = [f"{a} {b}".strip() for a, b in zip(cells, rows[i + 1])]
                    i += 1
                # Cellules fusionnées = noms répétés ("2016, 2016") : on supprime les doublons
                names = []
                for c in cells:
                    if c and (not names or names[-1] != c):
                        names.append(c)
                header = "Colonnes : " + ", ".join(names)
                i += 1
                continue

            if len(filled) == 1:                 # ligne de titre de section
                # (on ignore les fragments trop courts, ex. "continue" = fin d'un titre coupé)
                if len(filled[0]) >= 12:
                    section = filled[0]
            elif filled:
                parts = []
                if header:
                    parts.append(f"({header})")
                if section:
                    parts.append(f"[{section}]")
                parts.append(" | ".join(filled))
                rows_as_text.append(" ".join(parts))
            i += 1

    return rows_as_text, bboxes, header


# ---------------------------------------------------------------------------
# 4) Fonction principale
# ---------------------------------------------------------------------------
def _outside(bboxes):
    """Filtre pdfplumber : garde seulement les caractères HORS des tableaux."""
    def keep(obj):
        if obj.get("object_type") != "char":
            return True
        x = (obj["x0"] + obj["x1"]) / 2
        y = (obj["top"] + obj["bottom"]) / 2
        return not any(x0 <= x <= x1 and top <= y <= bottom for x0, top, x1, bottom in bboxes)
    return keep


def _two_column_text(page) -> str:
    """Lit une page en 2 colonnes dans le bon ordre : colonne gauche, puis colonne droite.

    Problème : la lecture standard suit chaque ligne de gauche à droite et MÉLANGE
    les deux colonnes ("...In 2021, the resistance... consumption of penicillin...").
    Méthode :
      1. on regroupe les mots en lignes visuelles (même hauteur sur la page) ;
      2. une ligne pleine largeur (titre, résumé, tableau) = un mot traverse le milieu de la page,
         ou l'écart au milieu est petit (< MIN_COLUMN_GAP) ;
      3. entre deux lignes pleine largeur, on écrit d'abord toute la colonne gauche,
         puis toute la colonne droite.
    """
    mid = page.width / 2
    words = sorted(page.extract_words(), key=lambda w: (round(w["top"]), w["x0"]))

    rows = []                                   # lignes visuelles
    for w in words:
        if rows and abs(rows[-1][0]["top"] - w["top"]) <= 3:
            rows[-1].append(w)
        else:
            rows.append([w])

    output, left, right = [], [], []

    def flush():
        output.extend(left + right)
        left.clear()
        right.clear()

    for row in rows:
        row.sort(key=lambda w: w["x0"])
        l_words = [w for w in row if w["x1"] <= mid + 3]
        r_words = [w for w in row if w["x1"] > mid + 3]
        crosses = any(w["x0"] < mid - 3 and w["x1"] > mid + 3 for w in row)
        # Écart horizontal au milieu de la ligne : ~28 pt entre 2 colonnes,
        # mais seulement 2-4 pt (un espace entre deux mots) dans une ligne pleine largeur.
        gap = (r_words[0]["x0"] - max(w["x1"] for w in l_words)) if l_words and r_words else None
        if crosses or (gap is not None and gap < MIN_COLUMN_GAP):   # ligne pleine largeur
            flush()
            output.append(" ".join(w["text"] for w in row))
        else:
            if l_words:
                left.append(" ".join(w["text"] for w in l_words))
            if r_words:
                right.append(" ".join(w["text"] for w in r_words))
    flush()
    return "\n".join(output)


def extract_text(doc: dict) -> tuple[list[dict], list[int]]:
    """Extrait les blocs (texte + lignes de tableaux) d'un document chargé par loader.py.

    Retourne (blocs, pages_illisibles).
    """
    meta = {k: doc[k] for k in ("doc_id", "file", "title", "year", "lang", "url")}
    blocks, garbled_pages = [], []
    header = ""

    with pdfplumber.open(doc["path"]) as pdf:
        for page_num, page in enumerate(pdf.pages, start=1):
            table_rows, bboxes, header = extract_tables(page, header)

            text_page = page.filter(_outside(bboxes))
            if doc.get("two_columns"):
                raw = _two_column_text(text_page)
            else:
                raw = text_page.extract_text() or ""
            if is_garbled(raw):
                garbled_pages.append(page_num)
                continue  # on n'indexe pas un texte illisible

            text = clean_text(raw)
            if len(text) > 30:   # on ignore les pages quasi vides (titres seuls, figures)
                blocks.append({**meta, "page": page_num, "type": "text", "content": text})
            for row_text in table_rows:
                blocks.append({**meta, "page": page_num, "type": "table", "content": row_text})

    return blocks, garbled_pages


def parse_documents(documents: list[dict], save: bool = True) -> list[dict]:
    """Parse tous les documents et sauvegarde le résultat dans data/processed/blocks.jsonl."""
    all_blocks = []
    for doc in documents:
        blocks, garbled = extract_text(doc)
        n_text = sum(b["type"] == "text" for b in blocks)
        n_table = sum(b["type"] == "table" for b in blocks)
        status = f"⚠ pages illisibles ignorées : {garbled}" if garbled else "texte lisible ✓"
        print(f"{doc['doc_id']:<18} {n_text:>3} blocs texte | {n_table:>3} lignes de tableau | {status}")
        all_blocks.extend(blocks)

    if save:
        PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
        out = PROCESSED_DIR / "blocks.jsonl"
        with open(out, "w", encoding="utf-8") as f:
            for b in all_blocks:
                f.write(json.dumps(b, ensure_ascii=False) + "\n")
        print(f"\n{len(all_blocks)} blocs sauvegardés dans {out.relative_to(PROCESSED_DIR.parent.parent)}")
    return all_blocks


if __name__ == "__main__":
    from src.loader import load_documents

    blocks = parse_documents(load_documents())

    # Affichage de vérification (captures Q4/Q5 de la fiche-réponse)
    print("\n--- Exemple de bloc TEXTE ---")
    ex = next(b for b in blocks if b["doc_id"] == "PAN_TN_2019" and b["page"] == 9)
    print(f"[{ex['doc_id']} | page {ex['page']} | {ex['type']}]")
    print(textwrap.fill(ex["content"][:600] + "...", width=100))
    print("\n--- Exemple de ligne de TABLEAU ---")
    ex = next(b for b in blocks if b["type"] == "table" and "60,9" in b["content"])
    print(f"[{ex['doc_id']} | page {ex['page']} | {ex['type']}]")
    print(textwrap.fill(ex["content"], width=100))