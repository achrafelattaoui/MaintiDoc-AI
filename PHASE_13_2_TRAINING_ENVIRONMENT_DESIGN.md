# Phase 13.2 — Conception de l'Environnement d'Entraînement (`PHASE_13_2_TRAINING_ENVIRONMENT_DESIGN.md`)

**Date :** 2026-12-22

---

## 1. Isolation de l'environnement

- **Répertoire dédié :** `training/` ([requirements-qlora.txt](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/training/requirements-qlora.txt), [train_qlora_qwen25.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/training/train_qlora_qwen25.py), [Modelfile.maintidoc-ft](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/training/Modelfile.maintidoc-ft)).
- **Création de l'environnement sur la future machine GPU privée :**
  ```bash
  python -m venv .venv-qlora
  source .venv-qlora/bin/activate
  pip install -r training/requirements-qlora.txt
  python training/train_qlora_qwen25.py --dry-run
  ```
- **Données en entrée (inchangées) :**
  - `maintidoc_train.jsonl` (`85` exemples ChatML vérifiés, dataset pilote).
  - `maintidoc_validation.jsonl` (`23` exemples séparés).
  - `maintidoc_quarantine.jsonl` (`2` exemples) et `eval/gold_v2.jsonl` `test` (`20` exemples) strictement exclus.
- **Note importante :** `85` exemples constituent un **dataset pilote** ; son extension requiert de véritables manuels industriels vérifiés (en remplacement des 2 placeholders `COMP-SCREW-002.pdf` et `PUMP-CENTRIF-001.pdf`).
