# PHASE 13.4 — Rapport Final de Préflight (Readiness Report)

**Date :** 2026-12-22  
**Verdict final :** **`NOT READY`**

## 1. Synthèse des vérifications

| Domaine | Résultat | Détails clés mesurés |
|---|---|---|
| Infrastructure GPU privée | **BLOQUANT** | `CUDA_avail: False`, `nvidia-smi` absent, PyTorch `2.15.0+cpu` |
| Ressources locales (RAM / Disque) | **BLOQUANT** | RAM dispo `4,30 Go` / `31,69 Go`, disque libre `5,65 Go` |
| Environnement logiciel QLoRA | **INCOMPLET** | `transformers 5.22.2` présent ; `peft`, `trl`, `bitsandbytes`, `accelerate`, `datasets`, `mlflow` absents (`None`) |
| Cache modèle `Qwen2.5-3B-Instruct` | **ABSENT** | Seuls `Qwen2.5-0.5B-Instruct` et `Qwen2.5-1.5B-Instruct` présents localement |
| Script `train_qlora_qwen25.py --dry-run` | **PASSÉ** | Exit code `0` (`seed=42`, `max_seq_length=2048`, `lora_r=16`, `lora_alpha=32`, `lr=0.0001`, `epochs=3`) |
| Dataset v2 (`maintidoc_train_v2.jsonl`) | **VALIDÉ** | `105` exemples à la racine, `0` doublon, `0` fuite `val`/`test`, `955–3 912` car. (moy. `1 783,4`) |
| Splits `val` / `test` / `quarantine` | **VALIDÉ** | `23` validation, `20` test (`eval/gold_v2.jsonl`), `2` quarantaine, intacts |
| Souveraineté & non-régression | **VALIDÉ** | Aucun entraînement lancé, aucune API LLM externe, `.venv`/RAG/Ollama/PostgreSQL intacts |

## 2. Anomalies mineures identifiées (hors blocage matériel)

1. **Emplacement du dataset v2 :** `maintidoc_train_v2.jsonl` se trouve à la racine du dépôt (`training/maintidoc_train_v2.jsonl` n'existe pas).
2. **Chemin par défaut du script :** `training/train_qlora_qwen25.py --dry-run` utilise encore `train_file="maintidoc_train.jsonl"` (v1) par défaut au lieu de `maintidoc_train_v2.jsonl`.

## 3. Conditions requises pour passer à `READY FOR TRAINING`

1. Provisionner un **serveur GPU privé** (NVIDIA CUDA >= 12 Go VRAM, >= 16 Go RAM libre, >= 25 Go disque libre).
2. Créer un environnement Python isolé (`.venv-qlora`) sur cette machine privée et y installer `training/requirements-qlora.txt` (`torch` CUDA, `peft`, `trl`, `bitsandbytes`, `accelerate`, `datasets`, `mlflow`).
3. Pré-positionner les poids `Qwen/Qwen2.5-3B-Instruct` dans le cache local privé.
4. Cibler explicitement `maintidoc_train_v2.jsonl` lors du lancement (ou corriger le chemin par défaut dans `training/train_qlora_qwen25.py`).

## 4. Liste des livrables Phase 13.4

- `PHASE_13_4_PRIVATE_GPU_FINAL_AUDIT.md`
- `PHASE_13_4_CUDA_COMPATIBILITY_REPORT.md`
- `PHASE_13_4_QLORA_ENVIRONMENT_VALIDATION.md`
- `PHASE_13_4_DATASET_V2_FINAL_AUDIT.md`
- `PHASE_13_4_MEMORY_AND_TRAINING_ESTIMATION.md`
- `PHASE_13_4_PRIVACY_SECURITY_VALIDATION.md`
- `PHASE_13_4_FINAL_READINESS_REPORT.md`
