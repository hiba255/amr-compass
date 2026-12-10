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
    },
]

# --- Contrôle qualité de l'extraction ----------------------------------------
# Si moins de 3 % des mots d'une page sont des "mots outils" courants (le, de, the, of...),
# le texte est probablement illisible (problème d'encodage de police).
GARBLED_THRESHOLD = 0.03
