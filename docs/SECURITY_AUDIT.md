# Audit de Sécurité Applicative (`docs/SECURITY_AUDIT.md`)

## Contrôles en place
- **RBAC SQL & MCP :** Filtrage `access_groups && user_groups` en base PostgreSQL et vérification RBAC dans `mcp_server/server.py` (`techniciens_stockage`, `responsables`). Protection contre l'usurpation de `user_groups` dans `/api/ask`.
- **Approbation humaine & HMAC :** `create_ticket` exige un jeton HMAC-SHA256 (TTL `300 s`) lié au `user_id` et au `content_hash` du brouillon, avec anti-rejeu PostgreSQL (`consumed_tokens`).
- **Injection SQL & Prompt Injection :** Requêtes SQL paramétrées (`psycopg`), séparation code/LLM (`risk_gate`, validation Pydantic, `detect_unanswerable_mismatch`), validation des citations.
- **Uploads & Path Traversal :** `app/core/uploads.py` vérifie extensions, taille, magic bytes et rejette `..`, `/`, `\`.
- **En-têtes HTTP & Rate Limiting :** `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Cache-Control: no-store` sur `/api/*`, `UserQuotaLimiter` sur `/api/ask`, anti-brute-force sur `/api/login`.
- **Secrets & Logs :** `SecretStr` via `pydantic-settings`, `validate_security_config()` au démarrage, `app/core/audit.py` filtre `FORBIDDEN_AUDIT_KEYS` et pseudonymise `user_id`.

## Limites connues
- La révocation JWT (`_REVOKED_JTIS`) et le rate limiting sont stockés en mémoire de processus (prévoir Redis en cas de déploiement multi-workers).
