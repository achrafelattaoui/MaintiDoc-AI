# Phase 13.0 — Stratégie de Fine-Tuning Proposée (`PHASE_13_0_FINE_TUNING_STRATEGY.md`)

**Date :** 2026-12-22  
**Statut :** Conception uniquement *(aucun entraînement ni conversion exécutés en Phase 13.0)*.

---

## 1. Architecture cible & pile logicielle

- **Modèle de base :** `Qwen/Qwen2.5-3B-Instruct` (distinct du modèle Ollama de production `qwen2.5:3b`, qui reste intact).
- **Méthode :** **QLoRA 4-bit (NF4)** via `transformers` + `peft` + `trl` (`SFTTrainer`) + `bitsandbytes` + `accelerate`.
- **Environnement d'entraînement requis :** GPU NVIDIA CUDA >= **12 Go VRAM** (ex. L4 24 Go, T4 16 Go ou RTX 3060 12 Go) + >= 30 Go disque libre.

---

## 2. Hyperparamètres candidats *(Estimations calibrées pour ~300–500 exemples ChatML)*

| Hyperparamètre | Valeur candidate | Justification |
| :--- | :--- | :--- |
| **Quantification** | 4-bit `nf4` (`bnb_4bit_use_double_quant=True`, `compute_dtype=bfloat16`/`float16`) | Réduit la VRAM d'entraînement à ~6–8 Go |
| **LoRA Rank (`r`) / Alpha** | `r = 16`, `lora_alpha = 32` | Capacité suffisante pour format JSON + style maintenance sans surparamétrer un petit corpus |
| **LoRA Dropout** | `0.05` | Régularisation face à un dataset de taille modeste |
| **Target modules** | `q_proj, k_proj, v_proj, o_proj, gate_proj, up_proj, down_proj` | Adaptation complète attention + MLP |
| **Learning rate** | `1e-4` à `2e-4` (cosine scheduler, `warmup_ratio=0.05`) | Standard QLoRA stable sur Qwen2.5-3B |
| **Batch size effectif** | `per_device_batch_size=2`, `gradient_accumulation_steps=8` (eff. `16`) | Stabilité des gradients sur 12–16 Go VRAM |
| **Epochs** | `2` à `3` (early stopping sur `eval_loss` / `val`) | Prévenir l'oubli catastrophique |
| **Max sequence length** | `2048` tokens | Cohérent avec `num_ctx=2048` en production texte |

---

## 3. Sauvegarde, export GGUF & préservation d'Ollama

1. Sauvegarder uniquement l'adaptateur LoRA (`adapter_model.safetensors`) et le tracer dans MLflow (`eval/mlflow_tracking.py`).
2. Fusionner (`merge_and_unload()`) vers un répertoire séparé, convertir en GGUF (`Q4_K_M` via `llama.cpp`), et enregistrer sous un **nouveau tag Ollama** (ex. `qwen2.5:3b-maintidoc-ft`), sans jamais écraser `qwen2.5:3b`.
3. Comparer `qwen2.5:3b` vs `qwen2.5:3b-maintidoc-ft` sur `val` puis sur `test` indépendant avant toute promotion.
