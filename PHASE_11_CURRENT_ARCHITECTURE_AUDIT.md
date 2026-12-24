# Phase 11 — Audit de l'Architecture Actuelle pour le Feedback et l'Évaluation Continue (`PHASE_11_CURRENT_ARCHITECTURE_AUDIT.md`)

**Date de l'audit :** 2026-12-20  
**Périmètre inspecté :** `app/agent/state.py`, `app/main.py`, `app/core/auth.py`, `app/core/audit.py`, `app/core/observability.py`, `db/migrations/001..006`, `eval/`, `app/templates/index.html`.

---

## 1. Modèles de conversations, messages et identifiants de réponse

- **`AgentOutput` (`app/agent/state.py` L56-71) :** contient `status`, `answer`, `citations`, `thread_id: str | None`, `metadata`.
- **Lacune identifiée :** `thread_id` est présent uniquement lorsque le graphe LangGraph crée/reprend un thread ; les réponses pré-calculées (`data/precomputed_demo.json`) n'ont pas d'identifiant de réponse stable. Or `/api/ask` génère déjà un `req_id = str(uuid.uuid4())` pour chaque requête.
- **Solution minimale :** Ajouter `response_id: str | None = None` sur `AgentOutput` et l'alimenter systématiquement dans `/api/ask` avec `req_id` (ou un UUID).

---

## 2. Authentification JWT & RBAC (`app/core/auth.py`)

- **Authentification :** Cookies `HttpOnly` JWT HS256 (`maintidoc_session`) + double-submit CSRF (`maintidoc_csrf` / `X-CSRF-Token`) ou `Authorization: Bearer <jwt>`.
- **Groupes utilisateurs existants :** `techniciens_stockage`, `responsables`, `lecteurs` (en `DEMO_MODE=True`, `demo_operator` reçoit `["techniciens_stockage"]`).
- **Règles d'accès pour Phase 11 :**
  - Soumettre / modifier / retirer son propre feedback : tout utilisateur authentifié (`_auth_user_dep` pour `POST`/`DELETE`, `_auth_user_read_dep` pour consulter **uniquement son propre** feedback sur une réponse).
  - Dashboard qualité (`GET /api/feedback/dashboard`) : réservé strictement au rôle **`responsables`** (HTTP `403` pour `techniciens_stockage` ou `lecteurs`).

---

## 3. Schéma PostgreSQL (`db/migrations/`)

- Migrations existantes : `001_initial_schema.sql` à `006_mcp_tickets_and_approvals.sql`.
- Aucune table `user_feedback` n'existe encore.
- Une migration versionnée **`007_user_feedback.sql`** (avec script de rollback documenté) doit stocker `feedback_id`, `response_id`, `user_id`, `rating` (`positive` / `negative`), `category`, `comment`, `response_status`, `citation_count`, `created_at`, `updated_at`, avec contrainte `UNIQUE (response_id, user_id)` garantissant un seul feedback actif par utilisateur et par réponse.

---

## 4. Logging, observabilité & métriques d'évaluation existantes

- **Audit JSONL (`app/core/audit.py`) :** journalise `ASK_COMPLETED`, `AUTH_LOGIN`, etc., avec `pseudonymize_user_id()` et filtrage des secrets (`FORBIDDEN_AUDIT_KEYS`).
- **Métriques Prometheus (`/metrics`, `app/core/observability.py`) :** compteurs `maintidoc_requests_total`, `maintidoc_requests_errors_total`, `maintidoc_timeouts_total`, `maintidoc_llm_calls_total`, `maintidoc_request_latency_mean_ms`.
- **Métriques RAG d'évaluation (`eval/results/runs/`) :** `phase6_final_test_20261219T171011Z_2c9e75` et `phase7_validation_20261220T120840Z_c5b5a9` fournissent `faithfulness`, `answer_relevance`, `citation_coverage`, `citation_validity_rate`, `hallucination_rate` et `retrieval_metrics.json`.
- **Absence de dashboard UI :** aucun panneau de suivi qualité des feedbacks n'existe encore dans `app/templates/index.html`.
