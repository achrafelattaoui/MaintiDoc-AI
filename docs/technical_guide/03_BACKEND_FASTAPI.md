# 03 — Backend FastAPI

### A. Présentation
- **Objectif :** Exposer l'API REST sécurisée de MaintiDoc AI, orchestrer l'authentification, les quotas, les documents, l'audio, l'agent RAG, les feedbacks et l'approbation humaine.
- **Rôle dans MaintiDoc AI :** Couche centrale d'application entre les clients (Web, Telegram, WhatsApp) et les moteurs internes (PostgreSQL, LangGraph, Ollama, Faster-Whisper).
- **Technologies utilisées :** FastAPI, Uvicorn, Pydantic v2, Starlette Middleware, `FileResponse`.

### B. Arborescence
- `app/main.py` (1053+ lignes, point d'entrée unique de l'API)
- `app/core/config.py`, `app/core/auth.py`, `app/core/observability.py`, `app/core/audit.py`

### C. Tableau des fichiers
| Fichier | Fonction principale | Classes/fonctions importantes | Importance |
|---|---|---|---|
| `app/main.py` | Routes REST, middlewares, singletons agent/ASR | `lifespan`, `security_headers_middleware`, `ask`, `login`, `logout`, `me`, `approve_ticket`, `ready`, `metrics` | Critique |
| `app/core/observability.py` | Métriques Prometheus et traces LangSmith | `MetricsCollector`, `trace_agent_run` | Élevée |
| `app/core/audit.py` | Journalisation JSONL sécurisée & quotas | `log_audit_event`, `UserQuotaLimiter`, `redact_sensitive_text` | Critique |

### D. Explication du fonctionnement
1. **Réception HTTP :** `security_headers_middleware` ajoute `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Content-Security-Policy` et `Cache-Control: no-store` sur `/api/*`.
2. **Dépendances d'auth :** `_auth_user_read_dep` (`GET`) et `_auth_user_dep` (`POST/DELETE` + CSRF) résolvent `AuthenticatedUser`.
3. **Validation Pydantic :** `LoginRequest`, `AskRequest`, `ApproveRequest`, `FeedbackSubmitRequest` valident types et longueurs max.
4. **Endpoints principaux :**
   - Auth : `POST /api/login`, `POST /api/logout`, `GET /api/me`.
   - Santé : `GET /health`, `GET /ready`, `GET /metrics`.
   - RAG & Approbation : `POST /api/ask`, `POST /api/approve`.
   - Documents & Images : `GET /api/documents/{id}`, `/pdf`, `/evidence`, `GET /api/images/{image_name}`.
   - Audio & Feedback : `POST /api/audio/transcribe`, `POST /api/feedback`, `GET /api/feedback/me/{id}`, `DELETE /api/feedback/{id}`, `GET /api/feedback/dashboard`.
   - Webhook Telegram optionnel : `POST /api/telegram/webhook`.

### E. Relations entre fichiers
`app/main.py` dépend de `app/core/*`, `app/agent/graph.py` (`MaintiDocAgent`), `app/rag/*`, `app/audio/asr.py` et `mcp_server/security.py`.

### F. Flux de données
Requête HTTP → Middleware headers → Dépendance `_auth_user_dep` → Validation Pydantic + Quota + Anti-spoofing → Service métier (`get_agent` / `PgVectorStore` / `FeedbackStore`) → Réponse JSON / `FileResponse`.

### G. Comment retrouver une fonction
- `ask` : `app/main.py` (~L695).
- `login` / `logout` / `me` : `app/main.py` (L323–L404).
- `approve_ticket` : `app/main.py` (~L960).

### H. Comment tester cette partie
```powershell
curl.exe -fsS http://127.0.0.1:8015/health
curl.exe -fsS http://127.0.0.1:8015/ready
.venv\Scripts\python.exe -m pytest tests\test_phase12_1_stabilization.py tests\test_web_auth_phase3_e2e.py -q
```

### I. Questions possibles du professeur
1. **Comment FastAPI gère-t-il les opérations bloquantes comme Ollama ?** Les endpoints synchrones (`def ask`, `def login`) sont exécutés par FastAPI/Starlette dans un threadpool (`run_in_threadpool`) pour ne pas bloquer la boucle asyncio.
2. **Quelle différence entre `/health` et `/ready` ?** `/health` vérifie uniquement que le processus FastAPI répond (`200`) ; `/ready` teste réellement la connexion PostgreSQL (`SELECT 1`, `503` si indisponible).
3. **Comment empêchez-vous l'usurpation d'identité dans `POST /api/ask` ?** En mode authentifié, si `req.user_groups` n'est pas un sous-ensemble de `user.user_groups` ou si `req.user_id != user.user_id`, FastAPI renvoie `403`.
4. **Comment le PDF est-il servi en toute sécurité ?** `_resolve_document_with_rbac` valide l'ID via regex `_DOC_ID_RE` et vérifie l'intersection `access_groups & user_groups` avant `FileResponse`.
5. **Comment fonctionne le mode démo vs production ?** En `ENVIRONMENT=production`, `DEMO_MODE` est interdit au démarrage (`validate_security_config`) ; toute route protégée sans session retourne `401`.
6. **Que fait `UserQuotaLimiter` ?** Limite chaque utilisateur à `USER_QUOTA_PER_MINUTE` (30 req/min) et renvoie `429` au-delà.
7. **Où sont enregistrés les événements d'audit ?** Dans `logs/security_audit.jsonl` via `log_audit_event()` avec pseudonymisation et rétention (`AUDIT_RETENTION_DAYS=90`).
8. **Comment les métriques sont-elles exposées ?** En format texte Prometheus sur `GET /metrics` via `MetricsCollector.render_prometheus()`.
9. **Pourquoi `use_mock=true` n'est-il pas utilisé en production par défaut ?** `AskRequest.use_mock` vaut `False` par défaut et le LLM réel (`OllamaClient`) interdit tout fallback silencieux vers un mock.
10. **Comment `POST /api/approve` reprend-il un workflow suspendu ?** Il vérifie l'habilitation (`_AUTHORIZED_TICKET_GROUPS`), génère un jeton HMAC-SHA256 à usage unique (`generate_approval_token`), puis appelle `agent.resume_approval(...)`.
