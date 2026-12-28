"""
database.py — SOURCE N°2 de l'Agentic RAG : la base SQL (SQLite).

Rôle :
  - build_database()     : crée data/amr.db à partir de db/schema.sql + db/seed.sql ;
  - get_schema()         : décrit les tables au LLM (pour qu'il écrive le SQL) ;
  - run_readonly_query() : exécute une requête en LECTURE SEULE, avec garde-fous.

Garde-fous SQL (lecture seule) :
  1. la base est ouverte en mode "ro" (read-only) : SQLite refuse toute écriture ;
  2. seule UNE requête SELECT (ou WITH ... SELECT) est acceptée ;
  3. les mots-clés d'écriture (INSERT, UPDATE, DELETE, DROP, ATTACH, PRAGMA...) sont refusés ;
  4. le nombre de lignes renvoyées est limité (SQL_MAX_ROWS).

Utilisation :
    python -m src.database                       # (re)crée la base et affiche un résumé
    python -m src.database "SELECT * FROM bacteries"
"""

import argparse
import re
import sqlite3

from src.config import DB_DIR, DB_PATH, SQL_MAX_ROWS

FORBIDDEN = re.compile(
    r"\b(insert|update|delete|drop|alter|create|replace|attach|detach|pragma|vacuum|reindex|trigger)\b",
    re.IGNORECASE,
)


def build_database() -> None:
    """Crée (ou recrée) la base SQLite à partir des scripts SQL du dossier db/."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB_PATH) as con:
        con.executescript((DB_DIR / "schema.sql").read_text(encoding="utf-8"))
        con.executescript((DB_DIR / "seed.sql").read_text(encoding="utf-8"))


def _connect_readonly() -> sqlite3.Connection:
    if not DB_PATH.exists():
        build_database()
    # mode=ro : connexion en lecture seule, imposée par SQLite lui-même
    return sqlite3.connect(f"file:{DB_PATH.as_posix()}?mode=ro", uri=True)


def get_schema() -> str:
    """Schéma lisible des tables + exemples de valeurs, envoyé au LLM."""
    with _connect_readonly() as con:
        lines = []
        tables = [r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        for t in tables:
            cols = con.execute(f"PRAGMA table_info({t})").fetchall()
            fks = con.execute(f"PRAGMA foreign_key_list({t})").fetchall()
            fk_map = {fk[3]: f"{fk[2]}.{fk[4]}" for fk in fks}
            col_txt = ", ".join(
                f"{c[1]} {c[2]}" + (f" -> {fk_map[c[1]]}" if c[1] in fk_map else "") for c in cols)
            lines.append(f"TABLE {t}({col_txt})")
        # Exemples de valeurs : aide le LLM à écrire les bons filtres (noms exacts)
        bact = [r[0] for r in con.execute("SELECT nom FROM bacteries")]
        atb = [f"{r[0]} ({r[1]}, {r[2]})" for r in con.execute(
            "SELECT molecule, classe, aware FROM antibiotiques")]
        lines.append("Valeurs de bacteries.nom : " + "; ".join(bact))
        lines.append("Valeurs de antibiotiques (molecule, classe, aware) : " + "; ".join(atb))
        lines.append("resistances.secteur : 'humain' ou 'animal' ; resistances.taux_pct en %.")
    return "\n".join(lines)


def check_sql(sql: str) -> str:
    """Vérifie qu'une requête est une lecture simple. Renvoie la requête nettoyée ou lève ValueError."""
    sql = sql.strip().strip("`").strip()
    sql = re.sub(r"^sql\s*", "", sql, flags=re.IGNORECASE).strip().rstrip(";").strip()
    if not sql:
        raise ValueError("requête vide")
    if ";" in sql:
        raise ValueError("une seule requête est autorisée")
    if not re.match(r"^(select|with)\b", sql, re.IGNORECASE):
        raise ValueError("seules les requêtes SELECT sont autorisées (lecture seule)")
    if FORBIDDEN.search(sql):
        raise ValueError("mot-clé d'écriture interdit (base en lecture seule)")
    return sql


def run_readonly_query(sql: str) -> dict:
    """Exécute une requête en lecture seule. Renvoie {sql, columns, rows, n_rows, truncated}."""
    sql = check_sql(sql)
    with _connect_readonly() as con:
        cur = con.execute(sql)
        columns = [d[0] for d in cur.description or []]
        rows = cur.fetchmany(SQL_MAX_ROWS + 1)
    truncated = len(rows) > SQL_MAX_ROWS
    rows = [list(r) for r in rows[:SQL_MAX_ROWS]]
    return {"sql": sql, "columns": columns, "rows": rows, "n_rows": len(rows), "truncated": truncated}


def rows_to_text(result: dict) -> str:
    """Met le résultat SQL sous forme de petit tableau texte (pour le prompt et l'affichage)."""
    if not result["rows"]:
        return "(aucune ligne)"
    head = " | ".join(result["columns"])
    body = "\n".join(" | ".join("" if v is None else str(v) for v in r) for r in result["rows"])
    return f"{head}\n{body}"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Base SQL AMR Compass")
    parser.add_argument("sql", nargs="?", help="requête SELECT à tester")
    args = parser.parse_args()
    if args.sql:
        print(rows_to_text(run_readonly_query(args.sql)))
    else:
        build_database()
        print(f"Base créée : {DB_PATH}\n")
        print(get_schema())
        with _connect_readonly() as con:
            for t in ("bacteries", "antibiotiques", "resistances"):
                n = con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                print(f"  {t:<14} {n} lignes")
