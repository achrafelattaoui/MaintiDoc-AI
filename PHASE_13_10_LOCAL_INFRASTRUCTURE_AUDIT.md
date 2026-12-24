# PHASE 13.10 — Audit de l'Infrastructure de Fine-Tuning Local

**Date :** 2026-12-23  
**Verdict final :** **`NOT READY`** *(Condition d'arrêt déclenchée : aucune infrastructure NVIDIA CUDA compatible disponible sur cette machine ; aucun contournement Colab/Cloud public utilisé.)*

---

## 1. Rapport matériel détaillé (mesures réelles)

| Ressource | Valeur mesurée | Exigence QLoRA 4-bit | Statut |
|---|---|---|---|
| **Système d'exploitation** | `Microsoft Windows 11 Pro 10.0.26300` | Windows + CUDA ou Linux + CUDA | OK |
| **CPU** | `8` cœurs | `>= 4` cœurs | OK |
| **RAM totale / libre** | `31,69 Go` / **`10,47 Go`** libres | `>= 16 Go` libres (`32 Go` recommandés) | **INSUFFISANT** (libre) |
| **GPU détecté** | `Intel(R) Iris(R) Xe Graphics` (pilote `32.0.101.7085`) | GPU NVIDIA CUDA (`>= 12 Go` VRAM) | **BLOQUANT** |
| **VRAM dédiée NVIDIA** | `0 Go` (`nvidia-smi` absent) | `12 Go` min (`16–24 Go` recommandés) | **BLOQUANT** |
| **Espace disque libre (`C:`)** | **`4,40 Go`** libres | `25–40 Go` libres | **BLOQUANT** |

---

## 2. Tableau de compatibilité logicielle (`.venv` actuel vs `training/requirements-qlora.txt`)

| Bibliothèque | État dans `.venv` (prod) | Cible `requirements-qlora.txt` | Statut |
|---|---|---|---|
| `torch` | `2.15.0+cpu` (`CUDA: False`, `CUDA_ver: None`) | `torch>=2.4.0,<2.7.0` (CUDA 12.1/12.4) | **INCOMPATIBLE (CPU-only)** |
| `transformers` | `5.22.2` | `transformers>=4.46.0,<5.0.0` | **ÉCART DE VERSION** |
| `peft` | `MISSING` | `peft>=0.13.0,<0.15.0` | **MANQUANT** |
| `trl` | `MISSING` | `trl>=0.12.0,<0.14.0` | **MANQUANT** |
| `bitsandbytes` | `MISSING` | `bitsandbytes>=0.44.0,<0.46.0` | **MANQUANT** |
| `accelerate` | `MISSING` | `accelerate>=1.0.0,<1.3.0` | **MANQUANT** |
| `datasets` | `MISSING` | `datasets>=3.0.0,<3.3.0` | **MANQUANT** |
| `mlflow` | `MISSING` | `mlflow>=2.17.0,<2.20.0` | **MANQUANT** |

*Note : `.venv` est l'environnement de production ; les dépendances QLoRA ne doivent pas y être installées.*

---

## 3. Poids du modèle, Dataset v2 et Script `--dry-run`

- **Poids `Qwen/Qwen2.5-3B-Instruct` en cache local HF :** **ABSENTS** (le cache contient `Qwen2.5-0.5B-Instruct`, `Qwen2.5-1.5B-Instruct`, `BAAI/bge-m3`, `BAAI/bge-reranker-v2-m3`, `clip-ViT-B-32`, `faster-whisper-*`).
- **Dataset v2 vérifié :** `maintidoc_train_v2.jsonl` = **`105`**, `maintidoc_validation.jsonl` = **`23`**, `eval/gold_v2.jsonl` (`test` gelé) = **`20`**.
- **Script [train_qlora_qwen25_v2.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/training/train_qlora_qwen25_v2.py) `--dry-run` :** **`exit code 0`**, utilise exclusivement des chemins locaux (`maintidoc_train_v2.jsonl`, `maintidoc_validation.jsonl`) et un tracking `mlflow` local (`maintidoc-qlora-qwen25-3b`).

---

## 4. Évaluation de la faisabilité QLoRA et décomposition mémoire GPU

- **Faisabilité sur la machine actuelle :** **IMPOSSIBLE** (absence de GPU NVIDIA CUDA, `4,40 Go` disque libre, `10,47 Go` RAM libre).
- **Estimation VRAM requise sur un futur GPU NVIDIA privé (`Qwen2.5-3B-Instruct`, NF4 4-bit, `r=16`, `alpha=32`, `batch=2`, `max_seq_length=2048`) :**
  1. **Poids quantifiés 4-bit NF4 :** `~2,0 à 2,5 Go`
  2. **Adaptateurs LoRA (`r=16`) + gradients LoRA :** `~0,3 à 0,5 Go`
  3. **États optimiseur (`AdamW` / `paged_adamw`) :** `~0,5 à 1,0 Go`
  4. **Activations (`batch=2`, `seq<=2048`, avec/sans gradient checkpointing) :** `~4,0 à 7,0 Go`
  5. **Overhead CUDA / PyTorch / fragmentation :** `~1,0 à 1,5 Go`
  - **Total estimé :** **`~8 à 12,5 Go` VRAM** -> **Minimum `12 Go` VRAM**, **`16–24 Go` VRAM recommandés**.

---

## 5. Dépendances manquantes et commandes d'installation (pour serveur GPU privé CUDA)

Dépendances manquantes (à installer uniquement dans un environnement isolé `.venv-qlora` sur une machine disposant d'un GPU NVIDIA CUDA `12.1` ou `12.4` et de `25–40 Go` libres) :
`torch` (CUDA), `transformers>=4.46.0,<5.0.0`, `peft`, `trl`, `bitsandbytes`, `accelerate`, `datasets`, `mlflow`, `sentencepiece`, `protobuf`.

**Commandes adaptées (Linux/Windows avec GPU NVIDIA CUDA 12.1/12.4 privé, ne pas exécuter sur ce poste sans GPU) :**
```bash
python -m venv .venv-qlora
# Linux: source .venv-qlora/bin/activate | Windows: .venv-qlora\Scripts\activate
pip install --index-url https://download.pytorch.org/whl/cu121 "torch>=2.4.0,<2.7.0"
pip install -r training/requirements-qlora.txt
python training/train_qlora_qwen25_v2.py --dry-run
```
