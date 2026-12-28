-- =============================================================================
-- Données de la base AMR Compass.
-- Résistance mesurée sur un antibiotique représentatif de la classe testée
-- (ex. imipénème pour les carbapénèmes, céfotaxime pour les C3G).
-- Catégories AWaRe : classification OMS (Bulletin OMS 2025 pour la catégorie Reserve).
-- =============================================================================

INSERT INTO bacteries (id, nom, gram, famille) VALUES
 (1, 'Escherichia coli',          'négatif', 'Entérobactéries'),
 (2, 'Klebsiella pneumoniae',     'négatif', 'Entérobactéries'),
 (3, 'Acinetobacter baumannii',   'négatif', 'Bacilles non fermentants'),
 (4, 'Staphylococcus aureus',     'positif', 'Staphylocoques'),
 (5, 'Streptococcus pneumoniae',  'positif', 'Streptocoques');

INSERT INTO antibiotiques (id, molecule, classe, aware) VALUES
 (1,  'Amoxicilline',               'Pénicillines',                    'Access'),
 (2,  'Pénicilline G',              'Pénicillines',                    'Access'),
 (3,  'Oxacilline',                 'Pénicillines M (méthicilline)',   'Access'),
 (4,  'Céfotaxime',                 'Céphalosporines 3e génération',   'Watch'),
 (5,  'Imipénème',                  'Carbapénèmes',                    'Watch'),
 (6,  'Méropénème',                 'Carbapénèmes',                    'Watch'),
 (7,  'Ciprofloxacine',             'Fluoroquinolones',                'Watch'),
 (8,  'Azithromycine',              'Macrolides',                      'Watch'),
 (9,  'Colistine',                  'Polymyxines',                     'Reserve'),
 (10, 'Céfidérocol',                'Céphalosporines (sidérophore)',   'Reserve'),
 (11, 'Ceftazidime-avibactam',      'Céphalosporines + inhibiteur',    'Reserve'),
 (12, 'Linézolide',                 'Oxazolidinones',                  'Reserve');

INSERT INTO resistances (bacterie_id, antibiotique_id, annee, secteur, taux_pct, source, page, remarque) VALUES
 -- E. coli / céphalosporines de 3e génération
 (1, 4, 2004, 'humain', 4.0,  'PAN Tunisie 2019', 9, NULL),
 (1, 4, 2014, 'humain', 17.0, 'PAN Tunisie 2019', 9, NULL),
 (1, 4, 2019, 'humain', 18.8, 'MPTF Tunisie 2023', 7, NULL),
 (1, 4, 2021, 'humain', 15.0, 'EMHJ 2026', 4, 'valeur approximative (environ 15 %)'),
 (1, 4, 2016, 'animal', 30.0, 'PAN Tunisie 2019', 11, 'aviculture, moyenne (Maamar et al. 2016)'),
 -- K. pneumoniae / carbapénèmes
 (2, 5, 2004, 'humain', 0.0,  'PAN Tunisie 2019', 9, 'résistance inexistante avant 2004'),
 (2, 5, 2014, 'humain', 6.0,  'PAN Tunisie 2019', 9, NULL),
 (2, 5, 2019, 'humain', 22.4, 'MPTF Tunisie 2023', 7, NULL),
 (2, 5, 2021, 'humain', 30.0, 'EMHJ 2026', 4, 'valeur approximative (environ 30 %)'),
 -- A. baumannii / carbapénèmes
 (3, 5, 2021, 'humain', 90.0, 'EMHJ 2026', 4, 'valeur approximative (environ 90 %)'),
 -- S. aureus / méthicilline
 (4, 3, 2019, 'humain', 17.6, 'MPTF Tunisie 2023', 7, 'SARM'),
 -- S. pneumoniae / pénicillines
 (5, 2, 2014, 'humain', 60.9, 'PAN Tunisie 2019', 78, 'sensibilité réduite (baseline du plan)'),
 (5, 1, 2014, 'humain', 42.0, 'PAN Tunisie 2019', 78, 'sensibilité réduite (baseline du plan)');
