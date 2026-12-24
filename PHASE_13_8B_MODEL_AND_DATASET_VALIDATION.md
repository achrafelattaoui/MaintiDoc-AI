# PHASE 13.8B — Validation Modèle et Dataset

**Date :** 2026-12-23  

## 1. Modèle (`Qwen/Qwen2.5-3B-Instruct`)

- **Téléchargement et intégrité des poids :** **non exécutés** (aucune machine GPU privée fournie et espace disque local insuffisant).
- **Modèle Ollama de production :** `qwen2.5:3b` intact.

## 2. Datasets et Script (`maintidoc_train_v2.jsonl`)

- `training/train_qlora_qwen25_v2.py` cible par défaut `maintidoc_train_v2.jsonl` (`105` exemples) et `maintidoc_validation.jsonl` (`23` exemples), validé par `--dry-run` (`exit code 0`).
- Le split `test` gelé (`eval/gold_v2.jsonl`, `20` exemples) reste strictement isolé et ne sera pas transféré vers l'environnement d'entraînement.
