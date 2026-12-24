# 08 — Authentification, Sessions, CSRF, RBAC et Sécurité

## A. Objectif de cette partie
Protéger MaintiDoc AI par une authentification persistante (JWT + cookies HttpOnly + révocation en base PostgreSQL), une protection CSRF, un contrôle d'accès par rôles (RBAC) filtrant jusqu'aux documents RAG, une limitation de débit (rate limiting) et une journalisation d'audit pseudonymisée.

## B. Fonctionnement détaillé
1. **Identifiants & Hachage** : connexion par email ou username + mot de passe vérifié par `verify_password` (`app/core/auth.py@L84`), jamais stocké en clair (`password_hash` dans PostgreSQL).
2. **Anti-brute-force** : `check_login_rate_limit@L42`, `record_failed_login@L50`, `clear_failed_logins@L58` bloquent les tentatives répétées.
3. **JWT + Sessions en base** : `create_session_token@L237` génère un JWT signé (`HS256` via `AUTH_SECRET_KEY`) contenant un `jti` unique enregistré dans la table `sessions` via `PostgresAuthStore.record_session@L123`.
4. **Cookies & CSRF** : `set_auth_cookies@L340` dépose le cookie de session `HttpOnly` et le cookie CSRF. Toute mutation (`POST /api/ask`, `/api/feedback`, `/api/logout`, etc.) vérifie le header CSRF (double-submit cookie) sauf flux explicitement exemptés ou tokens API dédiés.
5. **Révocation au Logout** : `POST /api/logout` appelle `revoke_session@L330` -> `PostgresAuthStore.revoke_session@L186`, invalidant le `jti` en base immédiatement, puis `clear_auth_cookies@L368`.
6. **RBAC & Isolation** : `_resolve_role_and_groups@L20` associe chaque rôle (`admin`/`manager`, `technician`, etc.) à ses `access_groups`. Le pipeline RAG filtre chaque chunk sur `access_groups`. Le Dashboard Qualité & Feedbacks est réservé aux responsables.
7. **Audit & Quotas** : `app/core/audit.py` pseudonymise les identifiants (`pseudonymize_user_id@L47`), masque les données sensibles (`redact_sensitive_text@L59`) et applique des quotas (`UserQuotaLimiter@L149`).
8. **Sécurité Uploads** : `app/core/uploads.py` assainit les noms (`sanitize_filename@L20`) et valide les *magic bytes* (`_has_valid_magic_bytes@L32`, `validate_uploaded_file@L44`).

## C. Étapes d'exécution (Login -> Requête -> Logout)
1. L'utilisateur soumet `POST /api/login` (email ou username + password).
2. `authenticate_user@L184` vérifie le rate limit, interroge `PostgresAuthStore.get_user_by_identifier@L105`, valide le hash.
3. Création du JWT (`jti`) + insertion dans `sessions` + pose des cookies (`set_auth_cookies@L340`).
4. Chaque requête suivante passe par `get_current_user@L374` qui appelle `verify_session_token@L274` et `PostgresAuthStore.validate_session@L160` (vérifie signature, expiration et non-révocation).
5. Lors de `POST /api/logout`, la session est révoquée en base et les cookies sont supprimés.

## D. Dossiers et fichiers impliqués
| Fichier | Rôle |
|---|---|
| `app/core/auth.py` | Logique JWT, rate limiting login, cookies, `get_current_user`, `authenticate_user` |
| `app/core/auth_store.py` | Persistance PostgreSQL des comptes (`users`) et sessions (`sessions`) |
| `app/core/audit.py` | Journalisation pseudonymisée, rédaction de secrets, rétention et quotas |
| `app/core/uploads.py` | Validation des fichiers uploadés (extensions + magic bytes) |
| `app/core/config.py` | Paramètres sécurité (`DEMO_MODE`, `ENVIRONMENT`, `AUTH_SECRET_KEY`, TTL) |
| `app/static/auth.js` | Interface Login/Logout, gestion état utilisateur et header CSRF côté navigateur |
| `db/migrations/008_web_auth_users_sessions.sql` | Schéma SQL `users` et `sessions` |

## E. Classes et fonctions importantes
- `app/core/auth.py` : `check_login_rate_limit@L42`, `record_failed_login@L50`, `clear_failed_logins@L58`, `AuthenticatedUser@L63`, `hash_password@L75`, `verify_password@L84`, `_get_dev_demo_users@L100`, `load_user_directory@L131`, `sync_users_to_db@L175`, `authenticate_user@L184`, `create_session_token@L237`, `verify_session_token@L274`, `revoke_session@L330`, `set_auth_cookies@L340`, `clear_auth_cookies@L368`, `get_current_user@L374`.
- `app/core/auth_store.py` : `_resolve_role_and_groups@L20`, `PostgresAuthStore@L39` (`ensure_tables_ready@L52`, `seed_accounts@L72`, `get_user_by_identifier@L105`, `record_session@L123`, `validate_session@L160`, `revoke_session@L186`).
- `app/core/audit.py` : `pseudonymize_user_id@L47`, `redact_sensitive_text@L59`, `sanitize_audit_details@L64`, `log_audit_event@L85`, `enforce_audit_retention@L117`, `UserQuotaLimiter@L149`.
- `app/core/uploads.py` : `UploadValidationError@L16`, `sanitize_filename@L20`, `_has_valid_magic_bytes@L32`, `validate_uploaded_file@L44`.

## F. Relations entre fichiers et communications
- `app/main.py` expose `/api/login`, `/api/logout`, `/api/me` et injecte `Depends(get_current_user)` sur les routes protégées.
- `app/static/auth.js` lit le cookie CSRF et l'envoie dans les headers des requêtes `fetch` effectuées par `app.js` et `feedback.js`.
- `telegram_bot/api_client.py` s'authentifie auprès de FastAPI via `/api/login` (`_ensure_auth`) pour obtenir un token valide.

## G. Technologies utilisées
- **JWT** (JSON Web Tokens avec `jti` pour révocation).
- **Cookies HttpOnly + CSRF Double-Submit**.
- **Hachage cryptographique de mots de passe** (`hash_password` / `verify_password`).
- **RBAC** (Role-Based Access Control propagé jusqu'aux requêtes pgvector).
- **CSP** (Content-Security-Policy sans événements JS inline).

## H. Tests qui valident cette partie
- `tests/test_phase17_auth_ui.py` (validation UI Login/Logout).
- Suite de tests auth/RBAC/sécurité dans `tests/` (`203 passed, 0 failed, 0 skipped` sur `pytest -m "not integration"`).

## I. Questions probables du professeur (Soutenance)
1. **Un JWT est normalement stateless ; comment permettez-vous sa révocation immédiate au logout ?**
   Chaque JWT embarque un identifiant unique `jti` stocké dans la table PostgreSQL `sessions`. `verify_session_token` appelle `validate_session` pour vérifier que la session n'est ni expirée ni révoquée.
2. **Comment protégez-vous l'application contre les attaques CSRF ?**
   Par le mécanisme double-submit cookie : un cookie CSRF lisible par `auth.js` doit être renvoyé dans un header HTTP sur les requêtes modificatrices, en complément du cookie de session `HttpOnly`.
3. **Comment le RBAC empêche-t-il un utilisateur non autorisé de voir des documents confidentiels via le RAG ?**
   L'utilisateur authentifié possède une liste `access_groups` résolue côté serveur (`_resolve_role_and_groups`), passée en filtre SQL dans PostgreSQL avant le retour des chunks.
4. **Comment les mots de passe sont-ils stockés ?**
   Uniquement sous forme de hash (`password_hash`) dans la table `users`, vérifiés par `verify_password` sans jamais être enregistrés en clair.
5. **Que se passe-t-il si un attaquant tente de deviner un mot de passe par force brute ?**
   `check_login_rate_limit` et `record_failed_login` limitent les tentatives échouées avant de bloquer temporairement la connexion.
6. **Comment les logs d'audit respectent-ils la confidentialité ?**
   `app/core/audit.py` pseudonymise les identifiants (`pseudonymize_user_id`) et supprime les motifs sensibles (`redact_sensitive_text`).
7. **Quelle différence entre `DEMO_MODE=true` et `DEMO_MODE=false` en production ?**
   En production (`DEMO_MODE=false`, `ENVIRONMENT=production`), les comptes de démonstration ne sont pas exposés automatiquement et des secrets stables (`AUTH_SECRET_KEY`, `MCP_APPROVAL_SECRET`) sont requis.
8. **Comment sécurisez-vous les fichiers uploadés (PDF/audio) ?**
   `validate_uploaded_file` vérifie non seulement l'extension mais aussi les *magic bytes* réels du fichier et assainit son nom (`sanitize_filename`).
9. **Qui a accès au Dashboard Qualité & Feedbacks ?**
   Uniquement les comptes disposant du rôle responsable/admin autorisé par le RBAC côté backend.
10. **Comment un client externe comme `telegram_bot` s'authentifie-t-il ?**
    Il utilise un compte de service dédié auprès de `/api/login` (`_ensure_auth`) et transmet son jeton JWT à `POST /api/ask`, sans contourner FastAPI.
