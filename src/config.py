"""
config.py — Paramètres centraux du projet AMR Compass.

Pourquoi ce fichier ?
On garde ici tout ce qui peut changer (chemins, catalogue du corpus, paramètres).
Les autres fichiers importent ces valeurs : on modifie à un seul endroit.
"""

from pathlib import Path

# --- Chemins -----------------------------------------------------------------
# ROOT = dossier racine du projet (le parent du dossier src/)
ROOT_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT_DIR / "data" / "raw"              # PDF d'origine
PROCESSED_DIR = ROOT_DIR / "data" / "processed"  # résultats intermédiaires (texte, tableaux)

# --- Catalogue du corpus -----------------------------------------------------
# Chaque document a des métadonnées fixes. Elles seront copiées dans chaque chunk,
# pour pouvoir citer la source, l'année et la langue dans les réponses.
CORPUS = [
    {
        "doc_id": "PAN_TN_2019",
        "file": "2019_PAN_Tunisie_RAM.pdf",
        "title": "Plan d'action national de lutte contre la résistance aux antimicrobiens en Tunisie 2019-2023",
        "publisher": "Ministère de la Santé / Ministère de l'Agriculture (Tunisie)",
        "year": 2019,
        "lang": "fr",
        "url": "https://cdn.who.int/media/docs/default-source/antimicrobial-resistance/amr-spc-npm/nap-library/30-aout-2019-version-finale-plan-national-de-lutte-contre-l-antibioresistance.pdf",
    },
    {
        "doc_id": "MPTF_TN_2023",
        "file": "2023_MPTF_Tunisie_AMR.pdf",
        "title": "AMR MPTF Country Proposal — Support the implementation of the AMR National Action Plan in Tunisia",
        "publisher": "FAO / WOAH / WHO / UNEP",
        "year": 2023,
        "lang": "en",
        "url": "https://mptf.undp.org/sites/default/files/documents/tunisia_amr-mptf_full_country_proposal_tunisia_2023_redacted.pdf",
    },
    {
        "doc_id": "WHO_RESERVE_2025",
        "file": "2025_OMS_Bulletin_Reserve.pdf",
        "title": "WHO definitions for reserve antibiotics (Bulletin of the World Health Organization)",
        "publisher": "World Health Organization",
        "year": 2025,
        "lang": "en",
        "url": "https://cdn.who.int/media/docs/default-source/bulletin/online-first/blt.25.293893.pdf",
    },
    {
        "doc_id": "EMHJ_TN_2026",
        "file": "2026_EMHJ_Consommation_ATB_Tunisie.pdf",
        "title": "Seven-year analysis of national antibiotic consumption in Tunisia (EMHJ 32(5))",
        "publisher": "Eastern Mediterranean Health Journal (WHO EMRO)",
        "year": 2026,
        "lang": "en",
        "url": "https://applications.emro.who.int/EMHJ/V32/05/1020-3397-2026-3205-270-277-eng.pdf",
        "two_columns": True,   # article de revue en 2 colonnes : lecture colonne par colonne
    },
]

# --- Chunking ----------------------------------------------------------------
# 1000 caractères ≈ 150-250 mots : assez pour contenir une idée complète,
# assez court pour que la recherche reste précise.
CHUNK_SIZE = 1000
# 150 caractères répétés entre 2 chunks voisins : une phrase coupée à la frontière
# reste compréhensible dans au moins un des deux chunks.
CHUNK_OVERLAP = 150
# Une ligne de tableau reste entière jusqu'à 1500 caractères (pour ne pas séparer
# un chiffre de son indicateur).
TABLE_MAX_SIZE = 1500
# Chunks plus courts que ça = bruit (numéro de page isolé "13", en-tête vide) -> supprimés.
MIN_CHUNK_CHARS = 25

# --- Embeddings (étape 4) ----------------------------------------------------
# Modèle servi en local par Ollama : multilingue (100+ langues), 300M paramètres.
EMBED_MODEL = "embeddinggemma"
EMBED_DIM = 768
# EmbeddingGemma attend un préfixe différent pour les questions et pour les documents
# (recommandation officielle de la fiche du modèle).
QUERY_PREFIX = "task: search result | query: "
DOC_PREFIX = "title: {title} | text: "
EMBED_BATCH_SIZE = 16  # nb de chunks envoyés à Ollama en une fois

# --- Vector store (étape 4) --------------------------------------------------
VECTOR_DIR = ROOT_DIR / "vector_store"
INDEX_PATH = VECTOR_DIR / "index.faiss"          # les vecteurs
METADATA_PATH = VECTOR_DIR / "metadata.jsonl"    # le chunk + ses métadonnées, même ordre que l'index

# --- Retrieval (étape 5) -----------------------------------------------------
# Nombre de chunks récupérés pour chaque question.
TOP_K = 5
# Score de similarité minimal (cosinus, entre -1 et 1) du MEILLEUR chunk.
# En dessous, on considère que le corpus ne contient pas la réponse.
# Calibré sur des tests réels : questions présentes ≈ 0.71, question absente ≈ 0.39.
MIN_SCORE = 0.50

# --- Génération (étape 6) ----------------------------------------------------
# LLM servi en local par Ollama (aucune donnée ne sort du PC).
# Plan B si MedGemma n'est pas téléchargé : "gemma3:4b" (même architecture de base).
LLM_MODEL = "medgemma:4b"
LLM_FALLBACK = "gemma3:4b"   # utilisé automatiquement si LLM_MODEL n'est pas installé
LLM_OPTIONS = {
    "temperature": 0.1,   # faible = réponses factuelles, peu d'invention
    "num_ctx": 4096,      # taille de la "mémoire de lecture" (prompt + chunks)
    "num_predict": 400,   # longueur max de la réponse (limite le temps de génération sur CPU)
}
KEEP_ALIVE = "30m"        # garde le modèle chargé en mémoire 30 min entre deux questions
INSUFFICIENT_MSG = "Information insuffisante : le corpus ne permet pas de répondre à cette question."

# --- Contrôle qualité de l'extraction ----------------------------------------
# Si moins de 3 % des mots d'une page sont des "mots outils" courants (le, de, the, of...),
# le texte est probablement illisible (problème d'encodage de police).
GARBLED_THRESHOLD = 0.03

# =============================================================================
# MINI-PROJET 2 : AGENTIC RAG MULTI-SOURCES
# =============================================================================

# --- Base SQL (source n°2) ----------------------------------------------------
DB_DIR = ROOT_DIR / "db"
DB_PATH = ROOT_DIR / "data" / "amr.db"          # fichier SQLite créé par src/database.py
SQL_MAX_ROWS = 50                                # garde-fou : nb max de lignes renvoyées

# --- Recherche Web (source n°3) -----------------------------------------------
WEB_MAX_RESULTS = 5
WEB_TIMEOUT = 15                                 # secondes

# --- Agents ---------------------------------------------------------------------
# Même LLM que le RAG classique, pour une comparaison dans des conditions comparables.
AGENT_MODEL = LLM_MODEL
AGENT_OPTIONS = {"temperature": 0.0, "num_ctx": 4096, "num_predict": 500}
MAX_RETRIES = 1            # reformulations max par agent quand le résultat est insuffisant
MAX_REFLECTIONS = 1        # corrections max par le Vérificateur (Reflection)
MAX_HISTORY_TURNS = 3      # mémoire conversationnelle : nb d'échanges gardés dans le prompt
MAX_QUESTION_CHARS = 500
