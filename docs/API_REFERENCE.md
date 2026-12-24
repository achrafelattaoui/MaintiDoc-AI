# Référence API FastAPI (`app/main.py`)

| Endpoint | Méthode | Auth | Description |
| :--- | :---: | :---: | :--- |
| `/health` | `GET` | Public | Sonde liveness (`{"status": "ok"}`). |
| `/ready` | `GET` | Public | Sonde readiness vérifiant PostgreSQL (`SELECT 1`). |
| `/metrics` | `GET` | Public | Métriques Prometheus texte (`maintidoc_*`). |
| `/api/login` | `POST` | Public (rate-limité) | Authentification PBKDF2, émet cookie JWT HS256 `HttpOnly` + cookie CSRF. |
| `/api/logout` | `POST` | JWT + CSRF | Révoque le `jti` et efface les cookies. |
| `/api/me` | `GET` | JWT / Demo | Retourne l'identité vérifiée côté serveur (`user_id`, `user_groups`). |
| `/api/ask` | `POST` | JWT + CSRF / Demo | Exécute l'agent LangGraph avec RBAC et quotas. |
| `/api/approve` | `POST` | JWT + CSRF | Valide ou rejette un brouillon de ticket (`interrupt()`), vérifie `user_id` et `content_hash`. |
| `/api/telegram/webhook` | `POST` | Secret Webhook | Reçoit les messages Telegram validés. |
