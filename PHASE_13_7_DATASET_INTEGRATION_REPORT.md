# PHASE 13.7 — Rapport d'Intégration du Dataset v2

**Date :** 2026-12-23  

## 1. Anomalie identifiée dans `training/train_qlora_qwen25.py`

- Le script initial `training/train_qlora_qwen25.py` conservait `train_file: str = "maintidoc_train.jsonl"` (v1, 85 exemples) par défaut et n'acceptait pas d'argument `--train-file`.

## 2. Correction versionnée appliquée (`training/train_qlora_qwen25_v2.py`)

- Sans modifier `training/train_qlora_qwen25.py` ni aucun dataset existant, création de [train_qlora_qwen25_v2.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/training/train_qlora_qwen25_v2.py) :
  - `train_file` par défaut : `maintidoc_train_v2.jsonl`
  - `val_file` par défaut : `maintidoc_validation.jsonl`
  - `output_dir` par défaut : `training/outputs/qwen25_3b_maintidoc_qlora_v2`
  - Support CLI `--train-file`, `--val-file` et `--dry-run` (validation des fichiers sans nécessiter CUDA).

## 3. Résultat du test `--dry-run` et `ruff`

- `.venv\Scripts\python.exe training\train_qlora_qwen25_v2.py --dry-run` -> `exit code 0` (`train_examples: 105`, `val_examples: 23`).
- `.venv\Scripts\ruff.exe check training/ --select E,F,W --ignore E501` -> `All checks passed!`.
- Split `test` (`eval/gold_v2.jsonl`, 20 exemples) strictement préservé et non référencé dans le script d'entraînement.
