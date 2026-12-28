-- =============================================================================
-- Base AMR Compass : surveillance de la résistance aux antibiotiques en Tunisie
-- 3 tables reliées par des clés étrangères.
-- Les chiffres viennent des 4 documents du corpus (colonnes source + page).
-- =============================================================================

PRAGMA foreign_keys = ON;

DROP TABLE IF EXISTS resistances;
DROP TABLE IF EXISTS antibiotiques;
DROP TABLE IF EXISTS bacteries;

-- Bactéries surveillées
CREATE TABLE bacteries (
    id          INTEGER PRIMARY KEY,
    nom         TEXT NOT NULL UNIQUE,       -- ex. 'Klebsiella pneumoniae'
    gram        TEXT NOT NULL CHECK (gram IN ('négatif', 'positif')),
    famille     TEXT NOT NULL               -- ex. 'Entérobactéries'
);

-- Antibiotiques et leur catégorie AWaRe de l'OMS
CREATE TABLE antibiotiques (
    id          INTEGER PRIMARY KEY,
    molecule    TEXT NOT NULL UNIQUE,       -- ex. 'Imipénème'
    classe      TEXT NOT NULL,              -- ex. 'Carbapénèmes'
    aware       TEXT NOT NULL CHECK (aware IN ('Access', 'Watch', 'Reserve'))
);

-- Taux de résistance observés (une ligne = une bactérie x un antibiotique x une année)
CREATE TABLE resistances (
    id              INTEGER PRIMARY KEY,
    bacterie_id     INTEGER NOT NULL REFERENCES bacteries(id),
    antibiotique_id INTEGER NOT NULL REFERENCES antibiotiques(id),
    annee           INTEGER NOT NULL,
    secteur         TEXT NOT NULL CHECK (secteur IN ('humain', 'animal')),
    taux_pct        REAL NOT NULL CHECK (taux_pct BETWEEN 0 AND 100),
    source          TEXT NOT NULL,          -- document du corpus
    page            INTEGER NOT NULL,
    remarque        TEXT
);

CREATE INDEX idx_res_bact ON resistances(bacterie_id);
CREATE INDEX idx_res_atb  ON resistances(antibiotique_id);
CREATE INDEX idx_res_annee ON resistances(annee);
