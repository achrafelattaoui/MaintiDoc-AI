# Phase 13.1 — Rapport Qualité du Dataset (`PHASE_13_1_DATASET_QUALITY_REPORT.md`)

**Date :** 2026-12-22

---

## 1. Contrôles automatisés exécutés (`tests/test_phase13_1_dataset.py` & `scratch/build_chatml_dataset.py`)

| Contrôle | Résultat | Détail |
| :--- | :---: | :--- |
| Validité JSONL & schéma ChatML | **PASS** | `85` train + `23` validation + `2` quarantaine + `108` métadonnées chargés sans erreur. |
| Rôles `[system, user, assistant]` & non-vide | **PASS** | 100 % conformes, `<retrieved_evidence>` présent dans chaque message `user`. |
| Doublons exacts intra-split | **PASS** | `0` doublon dans `train`, `0` doublon dans `validation`. |
| Fuites entre `train`, `validation` et `test` | **PASS** | `0` intersection de questions entre `train`, `validation` et `test` (`eval/gold_v2.jsonl`). |
| Quarantaine des cas `needs_human_review` | **PASS** | `Q082` et `Q088` isolés dans `maintidoc_quarantine.jsonl`. |
| Préservation de `eval/gold_v2.jsonl` et du RAG | **PASS** | Aucun fichier d'évaluation ni pipeline applicatif modifié. |

---

## 2. Exécution des tests

- `pytest tests/test_phase13_1_dataset.py -q --tb=short` : **3 passed, 0 failed**.
- `ruff check app/ mcp_server/ tests/ eval/ scripts/ --select E,F,W --ignore E501` : **All checks passed!**
