# PHASE 13.7 — Rapport de Préparation de l'Environnement QLoRA

**Date :** 2026-12-23  

## 1. Isolation stricte de l'environnement de production

- Conformément aux contraintes, **aucune dépendance QLoRA n'a été installée** dans le `.venv` de production ni dans l'image Docker `maintidoc-ai:phase13.5`.
- Aucun environnement virtuel QLoRA CUDA n'a été créé localement faute de GPU NVIDIA disponible.

## 2. Artefacts prêts pour le serveur GPU privé

| Fichier | Rôle | Statut |
|---|---|---|
| [requirements-qlora.txt](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/training/requirements-qlora.txt) | Dépendances verrouillées (`torch`, `transformers<5.0`, `peft`, `trl`, `bitsandbytes`, `accelerate`, `datasets`, `mlflow`) | **PRÊT** |
| [train_qlora_qwen25.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/training/train_qlora_qwen25.py) | Script v1 conservé intact | **PRÉSERVÉ** |
| [train_qlora_qwen25_v2.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/training/train_qlora_qwen25_v2.py) | Script v2 ciblant `maintidoc_train_v2.jsonl` par défaut + `--train-file` / `--val-file` | **CRÉÉ & VALIDÉ (`--dry-run` + `ruff`)** |
| [Modelfile.maintidoc-ft](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/training/Modelfile.maintidoc-ft) | Création du tag Ollama `qwen2.5:3b-maintidoc-ft` | **PRÊT** |

## 3. Procédure de création sur la future machine GPU privée

```bash
python3.11 -m venv .venv-qlora
source .venv-qlora/bin/activate
pip install -r training/requirements-qlora.txt
python training/train_qlora_qwen25_v2.py --dry-run
```
