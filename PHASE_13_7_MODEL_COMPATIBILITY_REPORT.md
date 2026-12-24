# PHASE 13.7 — Rapport de Compatibilité du Modèle

**Date :** 2026-12-23  
**Modèle cible :** `Qwen/Qwen2.5-3B-Instruct`  
**Modèle Ollama de production :** `qwen2.5:3b` (conservé intact)

## 1. Vérification du cache local et téléchargement

- Aucun poids `Qwen/Qwen2.5-3B-Instruct` n'a été téléchargé lors de cette phase (cache local HF : `Qwen2.5-0.5B-Instruct` et `Qwen2.5-1.5B-Instruct` uniquement).
- Le test de chargement réel du modèle et du tokenizer sur GPU n'a pas pu être exécuté localement faute de GPU CUDA et d'espace disque (`~5,71 Go` libres).

## 2. Compatibilité technique vérifiée par conception

- **Architecture :** `Qwen2.5-3B-Instruct` est compatible avec `AutoModelForCausalLM`, `AutoTokenizer` (`trust_remote_code=False`), `BitsAndBytesConfig` (4-bit NF4, double quantization), `LoraConfig` (`r=16`, `alpha=32`, `dropout=0.05`, projections `q/k/v/o/gate/up/down_proj`) et `trl.SFTTrainer`.
- **Format ChatML :** `maintidoc_train_v2.jsonl` (`105`) et `maintidoc_validation.jsonl` (`23`) utilisent le schéma `messages` (`system`, `user`, `assistant`) natif du template ChatML de `Qwen2.5-Instruct`, avec des longueurs (`955–3 912` caractères) couvertes par `max_seq_length=2048`.
- **Intégration Ollama :** après fusion LoRA et conversion GGUF `Q4_K_M`, `training/Modelfile.maintidoc-ft` créera le modèle distinct `qwen2.5:3b-maintidoc-ft` sans modifier `qwen2.5:3b`.
