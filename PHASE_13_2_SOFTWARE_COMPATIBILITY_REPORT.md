# Phase 13.2 — Rapport de Compatibilité Logicielle (`PHASE_13_2_SOFTWARE_COMPATIBILITY_REPORT.md`)

**Date :** 2026-12-22

---

## 1. Matrice de compatibilité (environnement isolé `training/requirements-qlora.txt`)

| Composant | Version cible verrouillée | Rôle | Compatibilité Production MaintiDoc |
| :--- | :--- | :--- | :--- |
| **Python** | `3.11` (`>=3.11,<3.13`) | Aligné sur MaintiDoc | Identique |
| **PyTorch + CUDA** | `torch>=2.4.0,<2.7.0` (CUDA 12.1/12.4) | Calcul tensoriel GPU `bf16`/`fp16` | Isolé du `.venv` CPU local |
| **Transformers** | `>=4.46.0,<5.0.0` | Chargement `Qwen2.5-3B-Instruct` | Verrouillé `<5.0` pour stabilité `trl`/`peft` |
| **PEFT** | `>=0.13.0,<0.15.0` | Adaptateurs LoRA | Isolé |
| **TRL** | `>=0.12.0,<0.14.0` | `SFTTrainer` / `SFTConfig` ChatML | Isolé |
| **bitsandbytes** | `>=0.44.0,<0.46.0` | Quantification 4-bit NF4 | Requis uniquement sur GPU CUDA Linux/Windows |
| **Accelerate** | `>=1.0.0,<1.3.0` | `device_map="auto"` | Isolé |
| **MLflow** | `>=2.17.0,<2.20.0` | Tracking local expériences QLoRA | Compatible avec `eval/mlflow_tracking.py` |

*(Aucune dépendance GPU n'a été installée dans le `.venv` de production ni dans l'image Docker `maintidoc-ai:phase12.2`.)*
