# PHASE 13.7 — Rapport de Compatibilité CUDA et PyTorch

**Date :** 2026-12-23  

## 1. État de la machine locale

- **PyTorch installé dans `.venv` (production) :** `2.15.0+cpu`
- **`torch.cuda.is_available()` :** `False`
- **`torch.version.cuda` :** `None`
- **`nvidia-smi` :** absent (`CommandNotFoundException`)

## 2. Spécification cible pour le serveur GPU privé

Selon `training/requirements-qlora.txt` :
- **CUDA cible :** `12.1` ou `12.4`
- **PyTorch CUDA cible :** `torch>=2.4.0,<2.7.0` (wheel `+cu121` ou `+cu124`)
- **Quantification :** `bitsandbytes>=0.44.0,<0.46.0` (NF4 4-bit, double quantization)
- **Précision de calcul :** `bfloat16` si `torch.cuda.is_bf16_supported()`, sinon `float16` (géré dynamiquement dans `training/train_qlora_qwen25_v2.py`).

## 3. Conclusion

Aucune vérification CUDA runtime n'est exécutable sur la machine locale faute de GPU NVIDIA. L'environnement `.venv` de production reste intact (`2.15.0+cpu`).
