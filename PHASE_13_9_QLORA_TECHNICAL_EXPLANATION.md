# PHASE 13.9 — Explication Technique QLoRA & Intégration Ollama

**Date :** 2026-12-23  

## 1. Choix de la méthode QLoRA sur `Qwen/Qwen2.5-3B-Instruct`

- **Quantification 4-bit NF4 (`BitsAndBytesConfig`) :** réduit les poids gelés du modèle de base (~3B paramètres) à ~2–2,5 Go VRAM avec `bnb_4bit_use_double_quant=True` et calcul en `bfloat16`/`float16`.
- **Adaptateurs LoRA (`LoraConfig`) :**
  - `r = 16`, `lora_alpha = 32` (facteur d'échelle `alpha/r = 2`), `lora_dropout = 0.05`.
  - Projections ciblées : `q_proj`, `k_proj`, `v_proj`, `o_proj`, `gate_proj`, `up_proj`, `down_proj`.
  - Seule une faible fraction des paramètres est entraînée, limitant le surapprentissage sur 105 exemples.
- **Optimisation & reproductibilité (`SFTConfig`) :**
  - `seed = 42`, `max_seq_length = 2048`, `learning_rate = 1e-4` (scheduler `cosine`, `warmup_ratio = 0.05`).
  - `per_device_train_batch_size = 2` x `gradient_accumulation_steps = 8` (batch effectif = `16`), `num_train_epochs = 3`.
  - `EarlyStoppingCallback(patience=3)` sur `eval_loss` (`eval_steps=10`) + tracking local MLflow.

## 2. Export GGUF et intégration Ollama (cible)

1. Sauvegarde de l'adaptateur LoRA (`final_adapter/`).
2. Fusion des poids LoRA dans le modèle de base `Qwen2.5-3B-Instruct` en FP16/BF16.
3. Conversion en format **GGUF** quantifié (`Q4_K_M`, ~2 Go) pour exécution CPU/GPU rapide.
4. Enregistrement dans Ollama via `training/Modelfile.maintidoc-ft` :
   `ollama create qwen2.5:3b-maintidoc-ft -f training/Modelfile.maintidoc-ft`
5. Conservation intacte de `qwen2.5:3b` comme modèle de secours et maintien du pipeline RAG.
