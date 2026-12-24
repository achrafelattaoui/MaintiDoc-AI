# Phase 13.1 — Statistiques Réelles du Dataset (`PHASE_13_1_DATASET_STATISTICS.md`)

**Date :** 2026-12-22

---

## 1. Répartition globale des fichiers produits

| Fichier | Split / Rôle | Nombre d'exemples |
| :--- | :--- | :---: |
| [maintidoc_train.jsonl](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/maintidoc_train.jsonl) | Entraînement QLoRA vérifié | **85** |
| [maintidoc_validation.jsonl](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/maintidoc_validation.jsonl) | Validation séparée | **23** |
| [maintidoc_quarantine.jsonl](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/maintidoc_quarantine.jsonl) | Quarantaine (`needs_human_review`) | **2** |
| `eval/gold_v2.jsonl` (`split=test`) | Test indépendant gelé | **20** *(intact)* |

---

## 2. Répartition des 85 exemples `train` par catégorie

| Catégorie | Effectif |
| :--- | :---: |
| `table_lookup` | 12 |
| `unanswerable` | 11 |
| `factual` | 10 |
| `prompt_injection` | 10 |
| `technical_code` | 7 |
| `component` | 7 |
| `visual_diagram` | 6 |
| `maintenance_procedure` | 6 |
| `alarm_diagnosis` | 6 |
| `multi_hop` | 6 |
| `ambiguous` | 3 |
| `safety_prevention` | 1 |
| **Total `train` vérifié** | **85** |

---

## 3. Écart par rapport à l'objectif initial de 300 exemples

- **Obtenu :** **85** exemples `train` vérifiés (écart de **-215** exemples).
- **Cause racine constatée :** `COMP-SCREW-002.pdf` (`468 octets`) et `PUMP-CENTRIF-001.pdf` (`470 octets`) sont des fichiers placeholders vides, laissant `SAN-MAN-001.pdf` (9 pages) comme unique source technique réelle. Conformément à la règle stricte anti-gonflage, aucun exemple artificiel n'a été fabriqué.
