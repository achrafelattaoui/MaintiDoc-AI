# Exploitation, CI/CD et Monitoring (`OPERATIONS_AND_MONITORING.md`)

## Pipeline CI/CD (`.github/workflows/ci.yml`)
Exécuté à chaque `push` / `pull_request` sur `main` et `master` :
1. `ruff check app/ mcp_server/ tests/ eval/ --select E,F,W --ignore E501`
2. `pytest -m "not integration" -q --tb=short`
3. Construction de l'image Docker (`docker build -t maintidoc-api:ci .`).

## Monitoring & Logs
- **Endpoints :** `/health` (liveness), `/ready` (PostgreSQL), `/metrics` (format Prometheus : `maintidoc_requests_total`, `maintidoc_requests_errors_total`, `maintidoc_timeouts_total`, `maintidoc_llm_calls_total`, `maintidoc_auth_failures_total`, `maintidoc_request_latency_mean_ms`).
- **Audit structuré :** `logs/security_audit.jsonl` (JSONL pseudonymisé, rétention configurable via `AUDIT_RETENTION_DAYS=90`, aucun secret ou prompt complet journalisé).
- **Sauvegardes PostgreSQL :** Scripts `scripts/backup_postgres.ps1` et `scripts/restore_postgres.ps1`.
