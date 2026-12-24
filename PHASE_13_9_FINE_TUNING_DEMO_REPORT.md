# PHASE 13.9 — Rapport de Démonstration Technique Fine-Tuning (Soutenance)

**Date :** 2026-12-23  
**Périmètre :** Démonstration reproductible sans entraînement réel (aucune courbe de loss fabriquée)

## 1. Commandes de démonstration reproductibles (sans GPU requis)

### A. Vérification du dataset v2 et de la configuration (`--dry-run`)
```powershell
.venv\Scripts\python.exe training\train_qlora_qwen25_v2.py --dry-run
```
**Sortie réelle observée :**
```json
{
  "datasets": {
    "train_examples": 105,
    "val_examples": 23
  },
  "config": {
    "base_model": "Qwen/Qwen2.5-3B-Instruct",
    "train_file": "maintidoc_train_v2.jsonl",
    "val_file": "maintidoc_validation.jsonl",
    "output_dir": "training/outputs/qwen25_3b_maintidoc_qlora_v2",
    "seed": 42,
    "max_seq_length": 2048,
    "lora_r": 16,
    "lora_alpha": 32,
    "lora_dropout": 0.05,
    "learning_rate": 0.0001,
    "num_train_epochs": 3,
    "per_device_train_batch_size": 2,
    "per_device_eval_batch_size": 2,
    "gradient_accumulation_steps": 8,
    "warmup_ratio": 0.05,
    "eval_steps": 10,
    "save_steps": 10,
    "early_stopping_patience": 3,
    "mlflow_experiment": "maintidoc-qlora-qwen25-3b"
  }
}
```

## 2. État honnête pour le jury

| Élément | Statut | Preuve |
|---|---|---|
| Dataset ChatML v2 (`105` train / `23` val / `20` test gelés) | **EXÉCUTÉ & VALIDÉ** | `0` doublon, `0` fuite `test` |
| Script QLoRA v2 (`train_qlora_qwen25_v2.py`) | **EXÉCUTÉ EN DRY-RUN** | `exit code 0`, `ruff` clean |
| Dépendances isolées (`training/requirements-qlora.txt`) | **PRÉPARÉ** | Verrouillées pour GPU CUDA 12.1/12.4 |
| Modelfile Ollama (`qwen2.5:3b-maintidoc-ft`) | **PRÉPARÉ** | Conserve `qwen2.5:3b` intact |
| Entraînement QLoRA réel & export GGUF | **NON EXÉCUTÉ** | Machine locale sans GPU NVIDIA CUDA |
