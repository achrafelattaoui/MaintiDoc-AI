# Phase 13.4 — Rapport de Compatibilité CUDA (`PHASE_13_4_CUDA_COMPATIBILITY_REPORT.md`)

**Date :** 2026-12-22

---

## 1. Mesures CUDA / cuDNN

| Composant | Valeur mesurée | Statut |
| :--- | :--- | :---: |
| `nvidia-smi` | Non disponible (`CommandNotFoundException`) | **Absent** |
| `torch.__version__` | `2.15.0+cpu` | **CPU-only** |
| `torch.cuda.is_available()` | `False` | **Inactif** |
| `torch.version.cuda` | `None` | **Absent** |
| `torch.backends.cudnn.version()` | `None` | **Absent** |

---

## 2. Impact sur l'entraînement QLoRA

- `bitsandbytes` (quantification 4-bit NF4) et `bf16`/`fp16` CUDA ne peuvent pas être testés ni exécutés sur cette machine.
- Sur le serveur GPU privé cible, installer un couple aligné CUDA `12.1`/`12.4` + `torch>=2.4.0,<2.7.0` + `bitsandbytes>=0.44.0,<0.46.0` (cf. `training/requirements-qlora.txt`).
