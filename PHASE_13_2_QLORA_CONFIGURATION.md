# Phase 13.2 — Configuration QLoRA Candidate (`PHASE_13_2_QLORA_CONFIGURATION.md`)

**Date :** 2026-12-22

---

## 1. Paramètres initiaux définis dans `training/train_qlora_qwen25.py` *(Non exécutés)*

- **Modèle de base :** `Qwen/Qwen2.5-3B-Instruct`
- **Quantification 4-bit :** `NF4`, double quantization (`bnb_4bit_use_double_quant=True`), `bfloat16` si supporté sinon `float16`.
- **LoRA :** `r=16`, `lora_alpha=32`, `lora_dropout=0.05`, `target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]`.
- **Entraînement & reproductibilité :**
  - `seed=42`, `max_seq_length=2048`
  - `learning_rate=1e-4` (scheduler `cosine`, `warmup_ratio=0.05`)
  - `per_device_train_batch_size=2`, `gradient_accumulation_steps=8` (batch effectif `16`)
  - `num_train_epochs=3`, `eval_strategy="steps"`, `eval_steps=10`, `EarlyStoppingCallback(patience=3)`
  - Sauvegarde des checkpoints dans `training/outputs/` + tracking **MLflow local** (`maintidoc-qlora-qwen25-3b`).

*(Ces hyperparamètres sont des valeurs de départ à valider par benchmark réel sur le GPU privé cible.)*
