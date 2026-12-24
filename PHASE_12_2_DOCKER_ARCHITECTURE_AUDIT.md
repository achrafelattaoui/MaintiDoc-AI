# Phase 12.2 — Audit Préalable de l'Architecture Docker (`PHASE_12_2_DOCKER_ARCHITECTURE_AUDIT.md`)

**Date :** 2026-12-21  
**Environnement Docker vérifié :** Docker Engine `29.10.1`, Docker Compose `v5.8.1`.

---

## 1. Configuration examinée (`Dockerfile`, `.dockerignore`, `docker-compose.yml`, `.env.example`)

- **`Dockerfile` :**
  - Build multi-stage `python:3.11-slim` (`builder` -> `runtime`).
  - Installation des dépendances depuis `pyproject.toml` (`pip install --prefix=/install .`), incluant `faster-whisper`, `python-multipart`, `sentence-transformers`, `langgraph`, `psycopg`, `pgvector`.
  - Exécution sous utilisateur non-root **`maintidoc` (UID `10001`, GID `10001`)**.
  - Copie explicite de `app/`, `mcp_server/`, `prompts/`, `db/`, `scripts/`, `data/raw/` (contenant `data/raw/san/SAN-MAN-001.pdf`) et `data/processed/` (contenant les 6 images extraites).
  - `EXPOSE 8000` et `HEALTHCHECK` sur `http://127.0.0.1:8000/health`.
- **`.dockerignore` :**
  - Exclut `.git`, `.venv`, `.env`, `.env.*` (sauf `.env.example`), `logs/`, `scratch/`, `legacy/`, `eval/results/`, `__pycache__`. Aucun secret ni fichier `.env` réel n'est embarqué.
- **`docker-compose.yml` :**
  - Service `postgres` (`pgvector/pgvector:0.8.0-pg16`, conteneur `maintidoc-postgres`, volume persistant nommé **`maintidoc_pgvector_data`**).
  - Service `api` (profils `app`, `prod`), `depends_on: postgres (service_healthy)`, volume persistant `maintidoc_logs`, `OLLAMA_BASE_URL=${OLLAMA_BASE_URL:-http://host.docker.internal:11434}`.

---

## 2. Points d'attention identifiés avant build

1. **Modèles HuggingFace (`BGE-M3`, `CLIP`, `faster-whisper-small`) :** non pré-téléchargés dans l'image (ce qui évite une image > 5 Go), nécessitant soit un accès réseau au premier appel soit un montage de cache `/home/maintidoc/.cache/huggingface`.
2. **Isolation réseau pour le test Phase 12.2 :** `maintidoc-postgres` écoute sur `127.0.0.1:5433` côté hôte et `5432` sur son réseau Docker interne (`maintidoc_default` / `projet_maintidoc_default`). Le conteneur API de validation devra être lancé sur un port libre (ex. `127.0.0.1:8015:8000`) sans perturber `8014` (serveur local), `5432` (FraudLens) ni `8000` (`fraudlens-api`).
3. **Diagnostic de l'erreur précédente `.docker/config.json` :** le refus d'accès survenait uniquement à l'intérieur du sandbox restreint ; hors sandbox (`BypassSandbox`), Docker Engine et Compose répondent normalement.
