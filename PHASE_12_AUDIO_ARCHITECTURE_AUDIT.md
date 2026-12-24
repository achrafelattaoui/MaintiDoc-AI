# Phase 12 — Audit de l'Architecture Audio (`PHASE_12_AUDIO_ARCHITECTURE_AUDIT.md`)

**Date de l'audit :** 2026-12-20  
**Périmètre inspecté :** `app/main.py`, `app/agent/graph.py`, `app/core/uploads.py`, `app/core/auth.py`, `Dockerfile`, `pyproject.toml`, environnement matériel & Python.

---

## 1. Architecture FastAPI & Point d'entrée RAG

- **Endpoint de question existant :** `POST /api/ask` (`app/main.py` L588) reçoit `AskRequest` (`question: str`, `image_name: str | None`, `user_groups`, `use_mock`, `use_precomputed`), vérifie l'identité (`Depends(_auth_user_dep)`), applique les quotas (`UserQuotaLimiter`), trace via `trace_agent_run()`, exécute `MaintiDocAgent.run()`, génère `response_id`, journalise l'audit et retourne `AgentOutput` (avec `citations` interactives Phase 10 et `response_id` pour le feedback Phase 11).
- **Point d'entrée unique conservé :** L'audio transcrit et validé par l'utilisateur doit être transmis **tel quel** comme `question` texte à `POST /api/ask`, garantissant zéro duplication du pipeline LangGraph / RAG / Reranking / Citations / Feedback.

---

## 2. Gestion des fichiers, uploads & Docker

- **Uploads existants (`app/core/uploads.py`) :** Validation stricte de nom de fichier (`sanitize_filename`), extensions, taille et magic bytes actuellement limitée aux `.pdf`, `.png`, `.jpg`, `.jpeg`, `.webp`. À étendre proprement pour les formats audio (`wav`, `mp3`, `m4a`, `webm`) avec contrôle de durée et suppression immédiate des fichiers temporaires (`try/finally`).
- **Docker (`Dockerfile`) :** Image multi-stage `python:3.11-slim` sans `ffmpeg` installé dans le conteneur. Un moteur ASR embarquant ses propres décodeurs (ex. `faster-whisper` via `av` / PyAV) évite d'alourdir le runtime Docker avec un binaire `ffmpeg` externe ou de risquer des erreurs de conversion sous Windows.

---

## 3. Ressources matérielles & Dépendances Python constatées

- **CPU / GPU :** `8` cœurs CPU logiques, `CUDA: False` (`torch==2.15.0` CPU).
- **Dépendances audio existantes :** Aucune bibliothèque ASR (`faster-whisper`, `openai-whisper`) ni `python-multipart` (requis par FastAPI pour `UploadFile` / `Form`) n'est encore installée dans `.venv`.
- **Authentification & Sécurité :** `_auth_user_dep` (JWT HS256 + CSRF / Bearer) et `UserQuotaLimiter` prêts à être appliqués à `POST /api/audio/transcribe`.
