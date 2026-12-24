# PHASE 13.6 — Exigences GPU Privé pour le Fine-Tuning QLoRA

**Date :** 2026-12-23  
**Cible :** `Qwen/Qwen2.5-3B-Instruct` -> export GGUF -> Ollama `qwen2.5:3b-maintidoc-ft`

## 1. Exigences matérielles (GPU privé)

| Ressource | Minimum requis | Recommandé |
|---|---|---|
| GPU NVIDIA CUDA | 12 Go VRAM (8 Go très serré à `max_seq_length=2048`) | **16 Go à 24 Go VRAM** (ex. RTX 4080/4090, A10, L4 privé) |
| RAM système libre | 16 Go | **32 Go** (pour fusion LoRA + conversion GGUF) |
| Espace disque libre | 25 Go | **40 Go+** (poids HF ~6-7 Go, checkpoints, GGUF Q4_K_M ~2 Go) |

## 2. Compatibilité logicielle (`training/requirements-qlora.txt`)

- `torch>=2.4.0,<2.7.0` (CUDA 12.1 / 12.4)
- `transformers>=4.46.0,<5.0.0` *(attention : `.venv` prod a `5.22.2` ; l'env GPU privé doit utiliser `requirements-qlora.txt` isolé)*
- `peft>=0.13.0,<0.15.0`
- `trl>=0.12.0,<0.14.0`
- `bitsandbytes>=0.44.0,<0.46.0` (quantification NF4 4-bit)
- `accelerate>=1.0.0,<1.3.0`, `datasets>=3.0.0,<3.3.0`, `mlflow>=2.17.0,<2.20.0`

## 3. Export GGUF et stratégie d'évaluation Base vs Fine-Tuné

1. Entraîner l'adaptateur LoRA sur GPU privé avec `maintidoc_train_v2.jsonl` et `maintidoc_validation.jsonl`.
2. Fusionner les poids LoRA + base, convertir en GGUF `Q4_K_M`, et enregistrer dans Ollama via `training/Modelfile.maintidoc-ft` sous le nom **`qwen2.5:3b-maintidoc-ft`** (en conservant `qwen2.5:3b` intact).
3. Comparer `qwen2.5:3b` (base) vs `qwen2.5:3b-maintidoc-ft` sur le split `test` gelé de `eval/gold_v2.jsonl` (20 scénarios) : *Faithfulness*, *Answer Relevance*, *Citation Validity*, *Abstention Accuracy*, *Hallucination Rate* et latence.
