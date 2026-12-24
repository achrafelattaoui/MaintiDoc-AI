# PHASE 13.5 — Rapport d'Optimisation de l'Image Docker

**Date :** 2026-12-22  
**Image générée :** `maintidoc-ai:phase13.5` (`b8a01fe71317`)

## 1. Modifications réalisées

- **`Dockerfile` :**
  - Multi-stage `python:3.11-slim` (`builder` -> `runtime`), `PIP_NO_CACHE_DIR=1`, `--no-compile`.
  - Séparation de l'installation de `torch` CPU-only, des dépendances `pyproject.toml`, puis du package local `maintidoc` (`--no-deps`).
  - Variables d'environnement runtime : `HF_HOME=/home/maintidoc/.cache/huggingface`, `HF_HUB_DISABLE_TELEMETRY=1`.
  - Création explicite de `/home/maintidoc/.cache/huggingface` avec permissions `maintidoc:maintidoc` (`10001:10001`).
  - Ajout explicite de `STOPSIGNAL SIGTERM`.
- **`.dockerignore` :**
  - Exclusion de `docs/`, `tests/`, `eval/`, `training/`, `*.md` (avec exception `!README.md`), `.github/`, `.vscode/`, `.idea/`, `**/__pycache__`, `**/*.pyc`, `**/*.pyo`, `*.sqlite*`, `*.db`.
  - Conservation stricte de `app/`, `mcp_server/`, `prompts/`, `db/`, `scripts/`, `data/raw/`, `data/processed/`.
- **`app/audio/asr.py` :**
  - Ajout du chargement prioritaire `local_files_only=True` avec fallback dans `FasterWhisperEngine._get_model()`.

## 2. Résultats image

| Indicateur | `maintidoc-ai:phase12.2` | `maintidoc-ai:phase13.5` | Écart |
|---|---:|---:|---:|
| Taille totale image | **10,9 Go** | **2,56 Go** | **-8,34 Go (-76,5 %)** |
| Couche `/install` | **7,09 Go** | **1,81 Go** | **-5,28 Go (-74,5 %)** |
| Contexte de build envoyé | ~12 Ko+ | **4,24 Ko** | Réduit |
| Temps de build complet (`builder` + `runtime`) | Non mesuré en 12.2 | `726,2 s` (téléchargement réseau inclus) | Reproductible |
| Rebuild stage `runtime` | - | `169,1 s` | Cache `builder` réutilisé |

## 3. Procédure de rollback

L'image précédente `maintidoc-ai:phase12.2` (`efa7de68a7a6`) a été **conservée intacte**. En cas de besoin, il suffit de relancer un conteneur sur `maintidoc-ai:phase12.2` ou de restaurer `Dockerfile`, `.dockerignore`, `docker-compose.yml` et `app/audio/asr.py` via `git checkout`.
