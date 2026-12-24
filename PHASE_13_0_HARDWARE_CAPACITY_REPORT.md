# Phase 13.0 — Rapport de Capacité Matérielle (`PHASE_13_0_HARDWARE_CAPACITY_REPORT.md`)

**Date :** 2026-12-22

---

## 1. Ressources matérielles réellement mesurées (`task-5088`)

| Ressource | Mesure réelle | Statut pour QLoRA `Qwen2.5-3B-Instruct` |
| :--- | :--- | :---: |
| **GPU / CUDA** | `cuda_available: False`, `nvidia-smi` absent | **BLOQUANT en local** *(QLoRA `bitsandbytes` 4-bit requiert un GPU NVIDIA CUDA >= 8–12 Go VRAM)* |
| **CPU** | `8` cœurs logiques (`4` cœurs physiques) | Insuffisant pour un fine-tuning QLoRA/LoRA raisonnable en temps (< 10–30× plus lent que GPU) |
| **RAM** | `31,69 Go` total, **`4,23 Go` disponibles** à l'instant de mesure | **TROP JUSTE** en local avec Docker/Postgres actifs |
| **Espace disque libre** | **`5,67 Go` libres** sur le lecteur courant | **INSUFFISANT** *(poids de base FP16 ~6 Go + checkpoints + GGUF nécessitent >= 25–30 Go libres)* |
| **Paquets ML** | `torch==2.15.0` (CPU), `transformers==5.22.2` ; `peft`/`trl`/`bitsandbytes`/`accelerate`/`datasets` absents | À installer dans l'environnement d'entraînement cible uniquement |

---

## 2. Besoins matériels estimés pour le Fine-Tuning *(Estimations)*

- **Entraînement QLoRA 4-bit (`Qwen2.5-3B-Instruct`, `max_seq_len=1024..2048`, `batch_size=1..2`) :**
  - **GPU requis :** 1× GPU NVIDIA >= **12 Go VRAM** (ex. RTX 3060 12 Go, RTX 4070, L4 24 Go, T4 16 Go en cloud/Colab/RunPod).
  - **RAM système recommandée :** >= 16 Go.
  - **Stockage libre requis :** >= **30 Go** (téléchargement poids HF + checkpoints LoRA + export fusionné + GGUF).

---

## 3. Conclusion matérielle

**La machine locale actuelle ne peut pas exécuter un Fine-Tuning QLoRA** (absence de GPU CUDA, `5,67 Go` disque libre, `4,23 Go` RAM libre). L'entraînement devra impérativement être déporté vers une machine/instance disposant d'un GPU CUDA >= 12 Go VRAM et >= 30 Go d'espace disque, puis le modèle GGUF résultant rapatrié vers Ollama en local.
