# Déploiement Docker (`Dockerfile` & `docker-compose.yml`)

## Services
- `postgres` : `pgvector/pgvector:0.8.0-pg16`, volume persistant `pgvector_data`, healthcheck `pg_isready`, port local `127.0.0.1:5432`.
- `api` (profils `app` / `prod`) : Build multi-stage Python 3.11-slim (`Dockerfile`), exécution sous utilisateur non-root `maintidoc` (UID `10001`), healthcheck HTTP sur `GET /health`, volume persistant `maintidoc_logs`.

## Commandes
```powershell
# Démarrer uniquement PostgreSQL (développement local)
docker compose up -d postgres

# Construire et démarrer PostgreSQL + API MaintiDoc
docker compose --profile app up -d --build
```

## Bonnes pratiques appliquées
- `.dockerignore` exclut `.env`, `.venv`, `.git`, `logs/`, `eval/results/`, `legacy/`.
- Aucun secret n'est embarqué dans l'image Docker.
- En production, définir `ENVIRONMENT=production`, `DEMO_MODE=false`, `AUTH_SECRET_KEY`, `MCP_APPROVAL_SECRET`, `AUTH_USERS_JSON` et un `POSTGRES_PASSWORD` fort.
