# Phase 8.1 — Audit Exhaustif de l'Architecture Existante (MaintiDoc)

**Date de l'audit :** 2026-12-20  
**Périmètre inspecté :** `app/`, `mcp_server/`, `tests/`, `eval/`, `data/`, `db/`, `docs/`, `scripts/`, `pyproject.toml`, `.env.example`, `docker-compose.yml`, `README.md`.

---

## 1. Matrice de complétude (Phase 8.1)

| Domaine | Statut | Preuves vérifiées dans le dépôt | Actions nécessaires |
| :--- | :--- | :--- | :--- |
| **Data preparation** | **PARTIALLY IMPLEMENTED** | `app/rag/ingest.py` (`DocumentExtractor`, PyMuPDF texte/tableaux/images, OCR fallback `_attempt_ocr`, `content_hash` + `ingest_config_hash`), `scripts/ingest_corpus.py`, `scripts/check_corpus.py`, `db/migrations/001..006`, `eval/gold_v2.jsonl` + `eval/validate_gold.py`. | Ajouter validation d'upload sécurisée, tests du pipeline de données, script de vérification/reproductibilité et documenter dans `docs/DATA_PREPARATION.md` & `docs/DATA_GOVERNANCE.md`. |
| **Fine-tuning** | **NOT IMPLEMENTED** *(NOT REQUIRED pour Qwen)* | 0 script LoRA/QLoRA/entraînement dans le dépôt. `docs/07_strategie_evaluation_mlops.md` évoque théoriquement `BGE-Reranker-v2-m3`, mais le corpus ne contient que 59 chunks (`train=72` dans `gold_v2.jsonl`). | Documenter formellement la décision technique dans `docs/MODEL_TRAINING_AND_FINE_TUNING.md` (pourquoi le fine-tuning Qwen n'est pas justifié à ce stade et quelle stratégie d'adaptation/reranking utiliser). |
| **Documentation** | **PARTIALLY IMPLEMENTED** | `README.md`, `docs/01_cadrage.md`..`08_feuille_de_route.md`, `docs/demo.md`, `docs/limites.md`, rapports Phases 4/6/7. Mais `docs/07_strategie_evaluation_mlops.md` est obsolète (cite Qdrant/Ragas) et `README.md` indique encore « 47 tests ». | Actualiser `README.md` et créer/compléter les 18 documents demandés dans `docs/` fidèles au code réel. |
| **LangSmith** | **NOT IMPLEMENTED** | 0 occurrence de `langsmith` ou `LANGCHAIN_TRACING_V2` dans `app/`, `eval/`, `pyproject.toml`, `.env.example`. | Implémenter un module d'observabilité optionnel (`app/core/observability.py`) compatible LangSmith (désactivable par défaut, filtrage strict des secrets/PII), tests et `docs/LANGSMITH_OBSERVABILITY.md`. |
| **MLflow** | **PARTIALLY IMPLEMENTED** | Bloc optionnel `import mlflow` uniquement dans `eval/run_retrieval_eval.py` (L402-411) si `mlflow.active_run()` est actif ; absent de `pyproject.toml`, `.env.example`, `run_phase6_final_eval.py` et `run_phase7_validation.py`. | Implémenter un tracker MLflow optionnel et propre (`eval/mlflow_tracking.py`) sans doublon avec LangSmith, tests unitaires et `docs/MLFLOW_EXPERIMENT_TRACKING.md`. |
| **JWT** | **PARTIALLY IMPLEMENTED** | `app/core/auth.py` implémente PBKDF2-HMAC-SHA256 (`310_000` itérations), sessions signées HMAC-SHA256 (`payload_b64.sig`), cookies `HttpOnly` + CSRF double-submit, `Bearer` token, révocation en mémoire `_REVOKED_JTIS`, `AUTH_SECRET_KEY` / `AUTH_USERS_JSON`. Ce ne sont pas des JWT RFC 7519 standard et `/api/login` n'a pas de rate limiting. | Ajouter support JWT RFC 7519 standard (`HS256`, `exp`, `iat`, `sub`, `jti`, validation stricte), rate limiting anti-brute-force sur `/api/login`, tests dédiés et `docs/AUTHENTICATION_AND_AUTHORIZATION.md`. |
| **Telegram** | **NOT IMPLEMENTED** | 0 occurrence de `telegram` dans tout le dépôt. | Implémenter un adaptateur/bot Telegram sécurisé (`app/integrations/telegram_bot.py` + endpoint webhook `/api/telegram/webhook` optionnel avec vérification `X-Telegram-Bot-Api-Secret-Token`, allowlist utilisateurs, rate limiting), tests et `docs/TELEGRAM_INTEGRATION.md`. |
| **Security** | **IMPLEMENTED** *(lacunes ciblées)* | RBAC SQL (`access_groups && user_groups`), `risk_gate` déterministe (`app/agent/safety.py`), `interrupt()` + `content_hash` sur `/api/approve`, HMAC-SHA256 TTL 300s + `consumed_tokens` (`mcp_server/security.py`), audit pseudonymisé (`app/core/audit.py`), `validate_security_config()`. Manque : rate limit login, validation upload, headers sécurité HTTP. | Ajouter rate limiting login, module de validation sécurisée des uploads (PDF/images/anti-path-traversal), middleware headers sécurité HTTP, tests et `docs/SECURITY_AUDIT.md`. |
| **Docker** | **PARTIALLY IMPLEMENTED** | `docker-compose.yml` présent uniquement pour `pgvector/pgvector:0.8.0-pg16` avec healthcheck `pg_isready` et volume `pgvector_data`. Aucun `Dockerfile`, aucun `.dockerignore`, pas de service API dans Compose. | Créer `Dockerfile` multi-stage non-root avec healthcheck, `.dockerignore`, compléter `docker-compose.yml` (profils `postgres` + `api`), actualiser `.env.example` et rédiger `docs/DOCKER_DEPLOYMENT.md`. |
| **CI/CD** | **NOT IMPLEMENTED** | Aucun workflow `.github/workflows/*.yml`. Seul `scripts/check_all.ps1` (manuel, compteur obsolète « 74 tests ») existe. | Créer `.github/workflows/ci.yml` (pytest, ruff, audit dépendances, build Docker), script backup/restore PostgreSQL et documenter dans `docs/OPERATIONS_AND_MONITORING.md`. |
| **Monitoring** | **PARTIALLY IMPLEMENTED** | Logs d'audit JSONL structurés (`app/core/audit.py`) avec rétention (`AUDIT_RETENTION_DAYS=90`), mesure latence dans `eval/`. Aucun endpoint `/health` ou `/metrics` dans `app/main.py`, ni script de sauvegarde `pg_dump`. | Ajouter `/health`, `/ready` et `/metrics` (compteurs requêtes, erreurs, latence, appels LLM/timeouts sans fuite de secrets), scripts `scripts/backup_postgres.ps1` / `restore_postgres.ps1` et `docs/OPERATIONS_AND_MONITORING.md`. |

---

## 2. Priorités et risques identifiés

1. **Priorité Critique (Sécurité & Exploitation) :**
   - Standardisation **JWT RFC 7519** + protection anti-brute-force sur `/api/login`.
   - Endpoints `/health`, `/ready`, `/metrics` + validation sécurisée des fichiers uploadés + headers de sécurité HTTP.
   - `Dockerfile` multi-stage non-root, `.dockerignore`, `docker-compose.yml` complet.
2. **Priorité Élevée (Observabilité & MLOps) :**
   - Observabilité **LangSmith** optionnelle et filtrée (sans fuite de secrets/PII).
   - Tracking **MLflow** réel et réutilisable dans `eval/` (distinct de LangSmith).
   - Scripts de **sauvegarde / restauration PostgreSQL** et workflow **CI/CD** GitHub Actions.
3. **Priorité Moyenne (Intégration & Documentation) :**
   - Intégration **Telegram** sécurisée (webhook + client bot, allowlist, rate limit, citations préservées).
   - Documentation complète et fidèle au code réel (18 fichiers dans `docs/` + `README.md`).

---

## 3. Plan d'implémentation proposé (Phases 8.2 à 8.13)

1. **Lot 1 — Authentification JWT & Sécurité applicative :** JWT HS256 standard dans `app/core/auth.py`, rate limiter `/api/login`, validation sécurisée des uploads (`app/core/uploads.py`), headers de sécurité HTTP dans `app/main.py`.
2. **Lot 2 — Monitoring, LangSmith, MLflow & Telegram :** `/health`, `/ready`, `/metrics`, `app/core/observability.py` (LangSmith optionnel), `eval/mlflow_tracking.py` (MLflow optionnel), `app/integrations/telegram_bot.py` + `/api/telegram/webhook`.
3. **Lot 3 — Docker, CI/CD & Sauvegardes :** `Dockerfile`, `.dockerignore`, `docker-compose.yml`, `.env.example`, `.github/workflows/ci.yml`, `scripts/backup_postgres.ps1` & `scripts/restore_postgres.ps1`.
4. **Lot 4 — Documentation complète :** Mise à jour de `README.md` et rédaction des 18 guides dans `docs/`.
5. **Lot 5 — Tests globaux & Rapport final :** `tests/test_phase8_readiness.py`, exécution de `pytest -m "not integration"` et `ruff`, puis `PHASE_8_GLOBAL_READINESS_REPORT.md`.
