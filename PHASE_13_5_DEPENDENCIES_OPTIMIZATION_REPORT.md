# PHASE 13.5 — Rapport d'Optimisation des Dépendances Python

**Date :** 2026-12-22  

## 1. Stratégie appliquée

1. Installation prioritaire de **PyTorch CPU-only** (`--index-url https://download.pytorch.org/whl/cpu`) -> `torch-2.16.0+cpu`.
2. Installation des dépendances de `pyproject.toml` avec `--extra-index-url https://download.pytorch.org/whl/cpu` et `--no-compile` (évite les `.pyc` dans `/install`) et `PIP_NO_CACHE_DIR=1`.
3. Installation du package local `maintidoc` avec `--no-deps` après `COPY app/` pour préserver le cache Docker des dépendances.
4. Vérification d'import critique directement dans le stage `builder` (`uvicorn.main`, `fastapi`, `torch`, `sentence_transformers`, `faster_whisper`, `langgraph`, `psycopg`).

## 2. Comparaison des packages avant / après

| Package / Dossier | Avant (`phase12.2`) | Après (`phase13.5`) | Gain |
|---|---:|---:|---:|
| `nvidia/` | 3 264,6 Mo | **0 Mo (supprimé)** | -3 264,6 Mo |
| `triton/` | 996,7 Mo | **0 Mo (supprimé)** | -996,7 Mo |
| `cuda/` | 30,1 Mo | **0 Mo (supprimé)** | -30,1 Mo |
| `torch/` | 1 184,4 Mo | **495,4 Mo** | -689,0 Mo |
| Couche `COPY /install /usr/local` | **7,09 Go** | **1,81 Go** | **-5,28 Go (-74,5 %)** |

## 3. Compatibilité vérifiée

Tous les modules critiques fonctionnent dans `maintidoc-ai:phase13.5` :
- `torch 2.16.0+cpu`
- `uvicorn 0.58.0` / `fastapi`
- `sentence-transformers 6.3.0` (`BGE-M3` + `CLIP ViT-B/32`)
- `faster-whisper 1.2.1` (`small`, `INT8`, `CPU`, `local_files_only=True`)
- `pymupdf 2.3`, `langgraph`, `psycopg`
