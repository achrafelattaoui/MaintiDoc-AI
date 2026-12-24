# Authentification JWT et Autorisation (`app/core/auth.py`)

## Mécanisme d'authentification
- **Mots de passe :** Hachage **PBKDF2-HMAC-SHA256** (`310 000` itérations, sel aléatoire 16 octets), comparaison constante `hmac.compare_digest`. Aucun mot de passe en clair.
- **Jetons JWT HS256 (RFC 7519) :** `create_session_token()` émet un JWT `header.payload.signature` (`alg: HS256`, `typ: JWT`, `sub`, `groups`, `iat`, `exp`, `jti`, `csrf`) signé avec `AUTH_SECRET_KEY`.
- **Vérification stricte (`verify_session_token`) :** Refuse `alg != "HS256"` (y compris `alg: none`), signatures invalides, jetons expirés (`exp`), et `jti` révoqués via `/api/logout` (`_REVOKED_JTIS`).
- **Protection CSRF & Cookies :** Cookies `maintidoc_session` (`HttpOnly`, `SameSite=lax`, `Secure` en production) et `maintidoc_csrf` (double-submit `X-CSRF-Token`).
- **Anti-brute-force :** `/api/login` bloque après 5 échecs sur 60 s (`HTTP 429`).

## Variables requises en production (`DEMO_MODE=false`)
- `AUTH_SECRET_KEY` (>= 32 caractères)
- `MCP_APPROVAL_SECRET` (>= 32 caractères)
- `AUTH_USERS_JSON` (annuaire JSON utilisateurs/groupes/hash PBKDF2)
