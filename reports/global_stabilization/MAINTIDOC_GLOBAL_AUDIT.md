# MaintiDoc AI — Audit Technique Global

**Date :** 2026-12-24  
**Périmètre :** Architecture complète (FastAPI, PostgreSQL 16 + pgvector, RAG hybride, LangGraph, Ollama, MCP, Faster-Whisper, Docker, Frontend, Telegram Bot).

---

## 1. Architecture & Composants Auditée

| Domaine | État réel constaté | Preuves |
|---|---|---|
| **Backend FastAPI** | Opérationnel (`maintidoc-api` healthy, `127.0.0.1:8015->8000`) | `/health`, `/ready` (`200`), en-têtes CSP + sécurité actifs |
| **PostgreSQL 16 + pgvector** | Opérationnel (`maintidoc-postgres`, `127.0.0.1:5433->5432`) | `9` tables (`documents`: 1, `text_chunks`: 59, `image_items`: 6, `users`: 3, `sessions`: 10, `tickets`: 4), `38` index |
| **Pipeline RAG & LangGraph** | Opérationnel (`BGE-M3` + `CLIP ViT-B/32` hors ligne + FTS + RRF) | `POST /api/ask` (`use_mock=false`) -> `answered`, `3` citations `SAN-MAN-001` |
| **Modèles IA & Ollama** | 100 % local (`qwen2.5:3b` par défaut en prod) | `OLLAMA_MODEL=qwen2.5:3b`, `http://host.docker.internal:11434` (`HTTP 200`), `qwen2.5:3b-maintidoc-ft` conservé en expérimental |
| **Authentification & RBAC** | Opérationnel (`ENVIRONMENT=production`, `DEMO_MODE=false`) | JWT HS256, PBKDF2, CSRF double-submit, persistance PostgreSQL, RBAC strict |
| **Interface Frontend** | Opérationnelle, 0 JS inline | `app.js`, `auth.js`, `feedback.js`, `sources.js`, `audio.js`, `avatar.js` |
| **Telegram Bot** | Opérationnel (`maintidoc-telegram-bot` healthy) | Long polling, allowlist numérique stricte, authentifié via `/api/login` + CSRF |
| **MCP & Audio ASR** | Préservés | `mcp_server/server.py` (HMAC + idempotence `consumed_tokens`), Faster-Whisper small INT8 (`10 Mo` max) |
| **Espace disque `C:`** | **Attention (`0,93 Go` libres)** | Seuil critique à surveiller (compaction `docker_data.vhdx` soumise à autorisation) |
