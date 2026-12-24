# Observabilité LLM avec LangSmith (`app/core/observability.py`)

## Rôle
LangSmith est réservé au **traçage d'exécution LLM/Agent** (latence des requêtes, métadonnées d'exécution, erreurs et timeouts), distinct de MLflow (suivi des expériences ML/RAG).

## Configuration
Par défaut, LangSmith est **désactivé** (`LANGSMITH_TRACING=false`). Pour l'activer :
```env
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=<votre_cle_langsmith>
LANGSMITH_PROJECT=maintidoc
```

## Confidentialité & Filtrage
- `build_safe_trace_metadata()` applique `sanitize_audit_details()` et n'envoie jamais de mots de passe, jetons JWT, secrets HMAC, ni `user_id` en clair (`user_pseudo` pseudonymisé).
- Les messages d'erreur sont nettoyés via `redact_sensitive_text()`.
- En l'absence de clé ou du package `langsmith`, `trace_agent_run()` fonctionne en no-op transparent sans impacter l'API.
