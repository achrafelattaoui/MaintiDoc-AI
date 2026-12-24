# PHASE 13.8A — Étude des Besoins GPU pour MaintiDoc AI

**Date :** 2026-12-23  
**Cible :** `Qwen/Qwen2.5-3B-Instruct` (`train_qlora_qwen25_v2.py`)

## 1. Paramètres du premier entraînement pilote

- **Modèle de base :** `Qwen/Qwen2.5-3B-Instruct`
- **Quantification :** QLoRA 4-bit NF4 (`double_quant=True`, `bf16` ou `fp16`)
- **LoRA :** `r=16`, `alpha=32`, `dropout=0.05` (projections `q/k/v/o/gate/up/down_proj`)
- **Dataset :** `maintidoc_train_v2.jsonl` (`105` exemples, `205 944` octets, max `3 912` caractères) + `maintidoc_validation.jsonl` (`23` exemples, `47 226` octets)
- **Batch & Séquence :** `per_device_train_batch_size=2`, `gradient_accumulation_steps=8` (batch effectif `16`), `max_seq_length=2048`, `num_train_epochs=3` (~`21` pas d'optimiseur au total)

## 2. Minimums techniques vs Configurations recommandées

| Ressource | Minimum technique | Configuration recommandée | Justification |
|---|---|---|---|
| **GPU NVIDIA CUDA** | `12 Go` VRAM *(8 Go possible uniquement en réduisant batch=1 et `max_seq_length<=1024` avec gradient checkpointing)* | **`16 Go` à `24 Go` VRAM** *(ex. RTX 4080/4090, RTX 3090, L4, A10)* | Poids 4-bit (~2–2,5 Go) + états LoRA/optimiseur + activations à `batch=2` / `seq<=2048` (~6–10 Go) |
| **RAM système libre** | `16 Go` | **`32 Go`** | Fusion LoRA + conversion FP16/GGUF `Q4_K_M` en mémoire CPU sans swap |
| **Stockage disque libre** | `25 Go` | **`40 Go+` SSD/NVMe** | Poids HF (~6–7 Go) + env `.venv-qlora` (~6 Go) + checkpoints + GGUF (~2 Go) |
| **CUDA / Driver** | CUDA `12.1` | **CUDA `12.1` ou `12.4`** | Compatibilité `torch>=2.4.0,<2.7.0` et `bitsandbytes>=0.44.0` |

## 3. Durée estimée du premier entraînement pilote

- Pour `105` exemples sur `3` époques (~`21` steps d'optimisation + `2` à `3` évaluations sur `23` exemples), la phase d'entraînement pur sur un GPU NVIDIA moderne (`16–24 Go` VRAM) est de l'ordre de **quelques minutes** (hors temps initial de téléchargement des poids HF et de conversion GGUF).
