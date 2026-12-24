# Phase 12.2 — Rapport de Validation du Conteneur Docker (`PHASE_12_2_DOCKER_VALIDATION_REPORT.md`)

**Date :** 2026-12-22  
**Conteneur testé :** `maintidoc-api-phase12-val` (`maintidoc-ai:phase12.2`, supprimé après test)  
**Port exposé :** `127.0.0.1:8015->8000/tcp` (aucun impact sur `8014` local, `5432` FraudLens ou `5433` MaintiDoc PostgreSQL)

---

## 1. Validation des endpoints & santé (`task-5036` & `task-5032`)

| Contrôle | Résultat | Preuve observée |
| :--- | :---: | :--- |
| `GET /health` | **PASS** | `200 {"status": "ok", "service": "maintidoc", "version": "0.1.0"}` |
| `GET /ready` (DB joignable) | **PASS** | `200 {"status": "ready", "postgres": "connected"}` |
| `GET /ready` (DB injoignable, `task-5032`) | **PASS** | `503 {"status": "not_ready", "postgres": "failed to resolve host..."}` |
| `GET /api/documents/SAN-MAN-001` | **PASS** | `200`, `title: "Manuel SAN-LAB 2000"`, `version: "1.1"`, `pdf_available: true` |
| `GET /api/documents/SAN-MAN-001/pdf?page=5` | **PASS** | `200`, `Content-Type: application/pdf`, signature `%PDF-` vérifiée |
| `GET /api/images/SAN-MAN-001_p05_image_01.png` | **PASS** | `200`, `Content-Type: image/png` |
| `GET /` (Interface web) | **PASS** | `200`, `"MaintiDoc AI"` présent |

---

## 2. Validation fonctionnelle, RBAC, persistance & sécurité

- **Sécurité conteneur :**
  - Exécution non-root : `uid=10001(maintidoc) gid=10001(maintidoc)`.
  - `/app/.env` absent dans l'image (`env_file_absent: true`).
  - `/app/data/raw/san/SAN-MAN-001.pdf` présent (`pdf_present_in_image: true`).
  - Healthcheck Docker : **`healthy`**.
- **RBAC & Authentification :**
  - Escalade de privilèges (`user_groups: ["techniciens_stockage", "responsables"]`) en `DEMO_MODE` -> **`403`** rejeté.
  - `POST /api/login` (`resp_demo`) -> **`200`** (cookie JWT HS256 + CSRF).
- **Persistance au redémarrage (`docker restart maintidoc-api-phase12-val`) :**
  - `POST /api/feedback` (`200`) -> `docker restart` -> `GET /api/feedback/dashboard` (`200`, `total_feedbacks: 1`) -> `DELETE /api/feedback/...` (`200`). Données PostgreSQL conservées dans `maintidoc_pgvector_data`.
- **Limites observées dans le test conteneur :**
  - `data/precomputed_demo.json` n'est pas copié dans `Dockerfile` (`data/raw/` et `data/processed/` seuls le sont), et les poids HuggingFace (`BGE-M3`, `CLIP`, `faster-whisper`) ne sont pas pré-cachés dans l'image ; l'inférence LLM/ASR en direct depuis le conteneur nécessite donc un accès au réseau hôte (`OLLAMA_BASE_URL=http://host.docker.internal:11434`) et le montage/téléchargement du cache modèles.
