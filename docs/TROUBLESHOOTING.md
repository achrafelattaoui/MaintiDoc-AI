# Guide de Dépannage (`TROUBLESHOOTING.md`)

- **`503` sur `/ready` ou erreur de connexion PostgreSQL :** Vérifier que `maintidoc-postgres` tourne (`docker ps`) et que `POSTGRES_HOST` / `POSTGRES_PORT` correspondent dans `.env`. Attention à ne pas entrer en conflit avec un autre conteneur PostgreSQL sur `5432`.
- **`ValueError` au démarrage en production :** Vérifier que `DEMO_MODE=false`, `AUTH_SECRET_KEY` (>= 32 chars), `MCP_APPROVAL_SECRET` (>= 32 chars), `AUTH_USERS_JSON` et un `POSTGRES_PASSWORD` fort sont bien fournis.
- **`HTTP 403 Jeton CSRF manquant ou invalide` :** Les requêtes `POST` authentifiées par cookie doivent inclure le header `X-CSRF-Token` égal au cookie `maintidoc_csrf` (ou utiliser `Authorization: Bearer <jwt>`).
- **`HTTP 429` sur `/api/login` :** Déclenché après 5 échecs consécutifs sur 60 s ; attendre 60 s avant de réessayer.
- **Latence élevée sur CPU :** `qwen2.5:3b` sur CPU prend ~35-40 s par requête. Activer `PROFILE=GPU` avec `qwen2.5vl:7b` sur serveur GPU ou utiliser `use_mock=true` pour les tests UI.
