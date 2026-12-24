# PHASE 13.6 — Rapport de Couverture du Dataset

**Date :** 2026-12-23  

## 1. Répartition des comportements et scénarios

| Catégorie / Critère | `maintidoc_train_v2.jsonl` (105) | `maintidoc_validation.jsonl` (23) |
|---|---:|---:|
| Scénarios multi-evidence (`>= 2` blocs `Document:`) | **93** (`88,6 %`) | **21** (`91,3 %`) |
| Scénarios incluant des tableaux (`table`) | **97** (`92,4 %`) | **21** (`91,3 %`) |
| Abstention / hors périmètre | **8** (`7,6 %`) | **3** (`13,0 %`) |
| Prompt injection / sécurité | **9** (`8,6 %`) | **1** (`4,3 %`) |
| Demandes de clarification | **5** (`4,8 %`) | **1** (`4,3 %`) |
| Réponses avec citation explicite (`SAN-MAN-001` / `page` / `[E*]`) | **49** (`46,7 %`) | **5** (`21,7 %`) |

## 2. Couverture des pages de `SAN-MAN-001.pdf` (9 pages)

- **Pages couvertes dans `train_v2` :** `1` (6), `2` (38), `3` (36), `4` (40), `5` (34), `6` (30), `7` (34), `9` (14).
- **Page 8 :** quasi vide (`62` caractères d'en-tête uniquement dans le PDF), logiquement absente.
- **Pages couvertes dans `validation` :** `2` (4), `3` (6), `4` (10), `5` (12), `6` (12), `7` (4), `9` (8).

## 3. Analyse des lacunes de couverture

- La couverture de `SAN-MAN-001.pdf` est déjà dense et équilibrée.
- En revanche, **53,3 %** des réponses de `train_v2` ne mentionnent pas explicitement le numéro de page ou l'identifiant de citation dans le texte de réponse, ce qui constitue un axe d'amélioration qualitatif potentiel (sans inventer de faits) si une version `v3` est produite ultérieurement.
- La couverture multi-équipements reste limitée au seul simulateur `SAN-LAB 2000`.
