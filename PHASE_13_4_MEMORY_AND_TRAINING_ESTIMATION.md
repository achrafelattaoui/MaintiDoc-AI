# PHASE 13.4 — Estimation Mémoire, Disque et Faisabilité d'Entraînement

**Date :** 2026-12-22  
**Cible :** `Qwen/Qwen2.5-3B-Instruct` (QLoRA 4-bit NF4, `r=16`, `alpha=32`, `max_seq_length=2048`)

## 1. Paramètres mesurés sur la machine locale

| Ressource / Paramètre | Valeur mesurée | Statut pour QLoRA |
|---|---:|---|
| GPU CUDA | Aucun (`CUDA_avail: False`, `nvidia-smi` absent) | **BLOQUANT** |
| VRAM | 0 Go | **BLOQUANT** |
| RAM totale / disponible | 31,69 Go / 4,30 Go | **INSUFFISANT** (4,30 Go dispo) |
| Espace disque libre | 5,65 Go | **INSUFFISANT** |
| CPU | 8 cœurs | CPU-only non viable pour QLoRA 3B |
| Dataset v2 (`maintidoc_train_v2.jsonl`) | 105 exemples (955 à 3 912 car., moy. 1 783,4 car.) | **VALIDÉ** |

## 2. Estimation théorique pour QLoRA 4-bit (`Qwen/Qwen2.5-3B-Instruct`)

- **Poids 4-bit NF4 en VRAM :** ~2,0 à 2,5 Go pour le modèle de base quantifié.
- **Adaptateurs LoRA (`r=16`), états optimiseur (`paged_adamw_8bit`), activations (`max_seq_length=2048`, batch=1 + gradient checkpointing) :** ~4 à 7 Go VRAM supplémentaires selon la longueur réelle de séquence.
- **Exigence minimale réaliste GPU :** GPU NVIDIA CUDA >= 12 Go VRAM recommandé (8 Go possible avec séquences courtes et gradient checkpointing, mais serré à `max_seq_length=2048`).
- **Exigence stockage disque :**
  - Poids HF `Qwen/Qwen2.5-3B-Instruct` (BF16/FP16) : ~6 à 7 Go.
  - Checkpoints LoRA + logs MLflow + fusion/export GGUF Q4_K_M (~2 Go) : ~5 à 10 Go supplémentaires.
  - **Total disque requis recommandé :** >= 20 à 25 Go libres (contre **5,65 Go** disponibles localement).
- **Exigence RAM CPU :** >= 16 Go de RAM libre recommandés pour le chargement/fusion des poids et la conversion GGUF (contre **4,30 Go** disponibles au moment de l'audit).

## 3. Impact des longueurs du dataset v2

- Longueur texte mesurée dans `maintidoc_train_v2.jsonl` :
  - Minimum : 955 caractères
  - Moyenne : 1 783,4 caractères (~450 à 600 tokens)
  - Maximum : 3 912 caractères (~1 000 à 1 300 tokens)
- La limite configurée `max_seq_length=2048` dans `training/train_qlora_qwen25.py` couvre largement l'ensemble des 105 exemples sans troncature.

## 4. Conclusion

L'entraînement QLoRA est **techniquement infaisable sur la machine locale actuelle** (absence de GPU CUDA, 5,65 Go de disque libre, 4,30 Go de RAM disponible) et doit être exécuté sur un **serveur GPU privé dédié** disposant d'au moins 12 Go de VRAM, 16 Go de RAM libre et 25 Go d'espace disque libre.
