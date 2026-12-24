# Phase 13.2 — Audit d'Infrastructure GPU Privée (`PHASE_13_2_GPU_INFRASTRUCTURE_AUDIT.md`)

**Date :** 2026-12-22

---

## 1. État du matériel local mesuré

- **CPU :** 8 cœurs logiques (4 cœurs physiques).
- **GPU / CUDA :** `cuda_available: False`, `nvidia-smi` absent.
- **RAM :** 31,69 Go total / 4,23 Go disponibles.
- **Disque libre :** 5,67 Go.
- **Verdict matériel local :** **Incompatible** avec QLoRA 4-bit (`bitsandbytes` requiert un GPU NVIDIA CUDA >= 12 Go VRAM et >= 30 Go disque libre).

---

## 2. Alternatives d'infrastructure interne / privée (sans dépense automatique ni cloud public)

1. **Station / Serveur GPU interne de l'organisation (recommandé) :**
   - 1× GPU NVIDIA **RTX 3060 (12 Go)**, **RTX 4070 Ti / 4090 (16–24 Go)** ou **L4 / A10G (24 Go)** sous contrôle de l'équipe, avec >= 32 Go RAM et >= 40 Go SSD libre.
2. **Séparation stricte entraînement / inférence :**
   - L'entraînement QLoRA s'exécute uniquement sur ce serveur GPU privé isolé ; seul l'artefact GGUF final est transféré vers le serveur Ollama local de MaintiDoc.
