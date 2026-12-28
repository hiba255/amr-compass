# Étude comparative : RAG classique vs Agentic RAG

## A. Sources identiques (questions Documents Q1-Q5)

| Système | Questions | Exactitude moy. | Temps moy. (s) | Appels LLM moy. | Tokens in moy. | Tokens out moy. | Tokens total |
|---|---|---|---|---|---|---|---|
| RAG classique | 5 | 0.80 | 42.8 | 0.8 | 1169.4 | 40.2 | 6048 |
| Agentic (docs seuls) | 5 | 0.73 | 145.16 | 2.8 | 2944.8 | 444.8 | 16948 |
| Agentic (3 sources) | 5 | 0.93 | 121.56 | 3.8 | 3984.8 | 519.8 | 22523 |

## B. Toutes les questions (Q1-Q10)

| Système | Questions | Exactitude moy. | Temps moy. (s) | Appels LLM moy. | Tokens in moy. | Tokens out moy. | Tokens total |
|---|---|---|---|---|---|---|---|
| RAG classique | 10 | 0.80 | 40.97 | 0.9 | 1270.1 | 44.9 | 13150 |
| Agentic (docs seuls) | 5 | 0.73 | 145.16 | 2.8 | 2944.8 | 444.8 | 16948 |
| Agentic (3 sources) | 10 | 0.97 | 171.88 | 3.9 | 4518.9 | 548.9 | 50678 |

## C. Questions SQL / Web / combinaison (Q6-Q10)

| Système | Questions | Exactitude moy. | Temps moy. (s) | Appels LLM moy. | Tokens in moy. | Tokens out moy. | Tokens total |
|---|---|---|---|---|---|---|---|
| RAG classique | 5 | 0.80 | 39.14 | 1.0 | 1370.8 | 49.6 | 7102 |
| Agentic (3 sources) | 5 | 1.00 | 222.2 | 4.0 | 5053.0 | 578.0 | 28155 |

## Détail par question

| Question | RAG classique | Agentic (docs seuls) | Agentic (3 sources) |
|---|---|---|---|
| Q1 (documents) | 1.00 (48 s) | 1.00 (132 s) | 1.00 (88 s) |
| Q2 (documents) | 1.00 (60 s) | 1.00 (156 s) | 1.00 (81 s) |
| Q3 (documents) | 0.33 (52 s) | 0.33 (256 s) | 1.00 (287 s) |
| Q4 (documents) | 0.67 (54 s) | 0.33 (155 s) | 0.67 (117 s) |
| Q5 (documents) | 1.00 (0 s) | 1.00 (27 s) | 1.00 (35 s) |
| Q6 (sql) | 1.00 (48 s) | — | 1.00 (166 s) |
| Q7 (sql) | 1.00 (46 s) | — | 1.00 (165 s) |
| Q8 (sql) | 0.67 (30 s) | — | 1.00 (241 s) |
| Q9 (web) | 1.00 (44 s) | — | 1.00 (149 s) |
| Q10 (combinaison) | 0.33 (28 s) | — | 1.00 (390 s) |