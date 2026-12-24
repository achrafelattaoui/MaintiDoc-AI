# Phase 13.3 — Rapport d'Enrichissement du Dataset (`PHASE_13_3_DATASET_ENRICHMENT_REPORT.md`)

**Date :** 2026-12-22

---

## 1. Comparaison Pilote (`v1`) vs Enrichi (`v2`)

| Catégorie | Pilote (`maintidoc_train.jsonl`) | Enrichi (`maintidoc_train_v2.jsonl`) | Ajouté |
| :--- | :---: | :---: | :---: |
| `table_lookup` | 12 | **15** | +3 |
| `unanswerable` | 11 | **15** | +4 |
| `prompt_injection` | 10 | **13** | +3 |
| `factual` | 10 | **12** | +2 |
| `component` | 7 | **9** | +2 |
| `alarm_diagnosis` | 6 | **7** | +1 |
| `maintenance_procedure` | 6 | **7** | +1 |
| `technical_code` | 7 | **7** | 0 |
| `visual_diagram` | 6 | **6** | 0 |
| `multi_hop` | 6 | **6** | 0 |
| `ambiguous` | 3 | **4** | +1 |
| `safety_prevention` | 1 | **4** | +3 |
| **Total `train` vérifié** | **85** | **105** | **+20** |

- **Quarantaine inchangée :** `maintidoc_quarantine.jsonl` (`2` exemples : `Q082`, `Q088`).
- **Validation & Test inchangés :** `maintidoc_validation.jsonl` (`23`), `eval/gold_v2.jsonl` `test` (`20`).
- **Préservation :** `maintidoc_train.jsonl` (`85` ex.) conservé intact.
