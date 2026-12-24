# Phase 13.1 — Rapport Final de Validation du Dataset (`PHASE_13_1_FINAL_VALIDATION_REPORT.md`)

**Date :** 2026-12-22  
**Verdict final :** **`READY WITH CONDITIONS`**

---

## 1. Critères de réussite vérifiés

- **Audit des 3 PDFs sources :** réalisé ([PHASE_13_1_SOURCE_DOCUMENT_AUDIT.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/PHASE_13_1_SOURCE_DOCUMENT_AUDIT.md)).
- **Format ChatML & provenance séparée :** [maintidoc_train.jsonl](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/maintidoc_train.jsonl) (`85` exemples), [maintidoc_validation.jsonl](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/maintidoc_validation.jsonl) (`23` exemples), [maintidoc_quarantine.jsonl](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/maintidoc_quarantine.jsonl) (`2` exemples), [maintidoc_dataset_metadata.jsonl](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/maintidoc_dataset_metadata.jsonl) (`108` fiches).
- **Sécurité & abstentions :** `10` cas de prompt injection + `11` abstentions + `3` clarifications + `1` prévention sécurité intégrés.
- **Contrôles qualité (`tests/test_phase13_1_dataset.py`) :** `0` doublon, `0` fuite entre `train`, `validation` et `test` (`eval/gold_v2.jsonl` intact).
- **Tests & Ruff :** `3/3` tests `test_phase13_1_dataset.py` réussis, `ruff` clean (`All checks passed!`).

---

## 2. Condition explicite (`READY WITH CONDITIONS`)

- **Volume réel (`85` / `300` visés) :** deux des trois documents sources (`COMP-SCREW-002.pdf`, `PUMP-CENTRIF-001.pdf`) sont des placeholders vides de 1 page (`~22` caractères). Avant de lancer un entraînement QLoRA complet visant >= 300 exemples, il est recommandé d'importer de véritables manuels compresseurs/pompes afin d'enrichir le jeu d'entraînement sans gonflage artificiel.

---

## 3. Prochaine étape proposée — Phase 13.2

**Phase 13.2 : Préparation de l'environnement GPU externe** (provisionnement >= 12 Go VRAM CUDA / >= 30 Go disque, installation `peft`/`trl`/`bitsandbytes`/`accelerate`, script d'entraînement QLoRA reproductible + tracking MLflow, et export GGUF vers Ollama sous tag séparé).
