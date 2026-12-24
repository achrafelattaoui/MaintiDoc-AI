# Phase 13.4 — Validation de l'Environnement QLoRA (`PHASE_13_4_QLORA_ENVIRONMENT_VALIDATION.md`)

**Date :** 2026-12-22

---

## 1. Fichiers inspectés

- [requirements-qlora.txt](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/training/requirements-qlora.txt) : dépendances isolées verrouillées (`torch>=2.4.0,<2.7.0`, `transformers>=4.46.0,<5.0.0`, `peft>=0.13.0,<0.15.0`, `trl>=0.12.0,<0.14.0`, `bitsandbytes>=0.44.0,<0.46.0`, `accelerate>=1.0.0,<1.3.0`, `datasets>=3.0.0,<3.3.0`, `mlflow>=2.17.0,<2.20.0`).
- [train_qlora_qwen25.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/training/train_qlora_qwen25.py) : `--dry-run` exécuté avec succès (`seed=42`, `r=16`, `alpha=32`, `max_seq_length=2048`). *Point d'attention :* `train_file` vaut par défaut `"maintidoc_train.jsonl"` (`v1`) et devra pointer vers `"maintidoc_train_v2.jsonl"` lors du futur run.
- [Modelfile.maintidoc-ft](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/training/Modelfile.maintidoc-ft) : modèle distinct `qwen2.5:3b-maintidoc-ft`.

---

## 2. État des paquets & simulation hors-ligne

- **`.venv` de production (inchangé) :** `transformers==5.22.2`, `torch==2.15.0+cpu` ; `peft`, `trl`, `bitsandbytes`, `accelerate`, `datasets`, `mlflow` = `None`.
- **Cache HuggingFace local (`~\.cache\huggingface\hub`) :** contient `Qwen2.5-0.5B-Instruct` et `Qwen2.5-1.5B-Instruct`, **mais pas `Qwen/Qwen2.5-3B-Instruct`** (non téléchargé automatiquement depuis HuggingFace public).
- **Vérifications non exécutables en local :** chargement `BitsAndBytesConfig` NF4, initialisation LoRA GPU, `gradient_checkpointing` et sauvegarde/reprise de checkpoint sur CUDA.
- **MLflow local :** module `eval/mlflow_tracking.py` déjà validé par tests unitaires hors-ligne (`tests/test_phase8_readiness.py`).
