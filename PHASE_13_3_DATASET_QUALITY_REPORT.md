# Phase 13.3 — Rapport Qualité du Dataset (`PHASE_13_3_DATASET_QUALITY_REPORT.md`)

**Date :** 2026-12-22

---

## 1. Contrôles automatisés (`scratch/build_chatml_dataset_v2.py` & `tests/test_phase13_3_dataset.py`)

- **Format ChatML :** 100 % des `105` exemples `train` et `23` `validation` possèdent `[system, user, assistant]` non vides et un bloc `<retrieved_evidence>` tracé.
- **Déduplication & Diversité :** `0` doublon exact ; similarité Jaccard maximale mesurée entre les `20` nouveaux exemples et tous les exemples existants (`train` + `val` + `test`) = **`0,6154`** (< 0,80).
- **Traçabilité :** les `128` fiches de [maintidoc_dataset_metadata_v2.jsonl](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/maintidoc_dataset_metadata_v2.jsonl) référencent précisément document, pages et IDs de chunks PostgreSQL.
- **Tests exécutés :** `tests/test_phase13_1_dataset.py` + `tests/test_phase13_3_dataset.py` et `ruff` sans erreur.
