# PHASE 13.5 — Rapport Docker Compose et Sécurité

**Date :** 2026-12-22  

## 1. Améliorations apportées à `docker-compose.yml`

- **`OLLAMA_MODEL: ${OLLAMA_MODEL:-qwen2.5:3b}`** : corrige le défaut qui retombait sur `qwen2.5:7b`.
- **Cache Hugging Face persistant :** montage du volume nommé `hf_cache` (`maintidoc_hf_cache`) sur `/home/maintidoc/.cache/huggingface`, avec `HF_HOME=/home/maintidoc/.cache/huggingface` et `HF_HUB_DISABLE_TELEMETRY=1`.
- **Connectivité hôte :** ajout de `extra_hosts: ["host.docker.internal:host-gateway"]`.
- **Arrêt propre :** `stop_grace_period: 30s` (et `STOPSIGNAL SIGTERM` dans `Dockerfile`).
- **Limites de ressources :** `memory: 6G` (limite) et `512M` (réservation) sous `deploy.resources`.
- **Logs :** driver `json-file` avec rotation `max-size: "10m"`, `max-file: "3"` sur `postgres` et `api`.
- **Validation syntaxique :** `docker compose config --quiet` -> `exit code 0`.

## 2. Contrôles de sécurité et d'isolation

| Contrôle | Résultat | Preuve |
|---|---|---|
| Utilisateur non-root | **PASS** | `uid=10001(maintidoc) gid=10001(maintidoc)` |
| Exposition réseau | **PASS** | Binding strict sur `127.0.0.1` |
| Secrets dans l'image | **PASS** | `.env` et `.env.*` exclus par `.dockerignore` |
| `/health` | **PASS** | HTTP `200` (`147,1 ms`) |
| `/ready` DB disponible | **PASS** | HTTP `200` (`75,86 ms`, `postgres: connected`) |
| `/ready` DB indisponible | **PASS** | HTTP `503` vérifié sur `POSTGRES_PORT=5999` |
| Préservation FraudLens & volumes | **PASS** | `fraudlens-*` (`5432`, `8000`, etc.) et `maintidoc_pgvector_data` (`5433`) intacts |
