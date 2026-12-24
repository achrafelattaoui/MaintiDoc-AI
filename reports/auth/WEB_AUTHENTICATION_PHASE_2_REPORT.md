# Rapport Phase 2 — Authentification Web Persistante de MaintiDoc AI

**Date :** 2026-12-24  
**Verdict :** `PASS`

---

## 1. Sauvegarde et Migrations Créées

- **Sauvegarde préalable PostgreSQL :** `backups/maintidoc_pre_auth_phase2.sql` (`1 665 912` octets, `pg_dump` code 0).
- **Migration additive :** [008_web_auth_users_sessions.sql](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/db/migrations/008_web_auth_users_sessions.sql)
  - Table `users` (`id`, `username` UNIQUE, `email` UNIQUE, `password_hash`, `role`, `groups`, `is_active`, `created_at`, `updated_at`) avec contrainte `CHECK (role IN ('techniciens_stockage', 'responsables', 'lecteurs'))`.
  - Table `sessions` (`id`, `user_id` FK -> `users(id) ON DELETE CASCADE`, `jti` UNIQUE, `expires_at`, `revoked_at`, `created_at`).
- **Plan de restauration / rollback :** [008_web_auth_users_sessions_down.sql](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/db/migrations/rollbacks/008_web_auth_users_sessions_down.sql) (suppression des index et tables `sessions` et `users`) + dump complet `backups/maintidoc_pre_auth_phase2.sql`.

---

## 2. Stratégie de Migration des Comptes Existants

- `PostgresAuthStore.seed_accounts()` dans [auth_store.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/core/auth_store.py) insère de manière idempotente (`ON CONFLICT (username) DO NOTHING`) les comptes issus de `AUTH_USERS_JSON` (si défini) et, hors `production`, les 3 comptes existants (`tech_demo`, `resp_demo`, `lecteur_demo` avec emails `@maintidoc.local`) sans jamais écraser ni supprimer les comptes existants.
- Vérification réelle en base `maintidoc` (`5433`) : 3 lignes présentes dans `users` (`tech_demo`, `resp_demo`, `lecteur_demo`).

---

## 3. Fichiers Modifiés / Créés

- [008_web_auth_users_sessions.sql](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/db/migrations/008_web_auth_users_sessions.sql) & [008_web_auth_users_sessions_down.sql](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/db/migrations/rollbacks/008_web_auth_users_sessions_down.sql)
- [auth_store.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/core/auth_store.py) : persistance PostgreSQL des utilisateurs, sessions, limite de sessions concurrentes (`MAX_CONCURRENT_SESSIONS_PER_USER = 10`) et révocation `revoked_at`.
- [auth.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/core/auth.py) : authentification par email ou username, propagation `email` dans le JWT HS256, validation/révocation persistante en base (avec fallback unitaire si DB absente).
- [config.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/core/config.py) : `AUTH_SECRET_KEY` obligatoire et `DEMO_MODE` interdit en `production` et `staging` (aucun secret éphémère hors `development`).
- [main.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/main.py) : `LoginRequest` accepte `email` ou `username`, `/api/login` et `/api/me` retournent `email`, `/api/logout` révoque en base et en mémoire.
- [index.html](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/templates/index.html) & [auth.js](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/static/auth.js) : libellé `Email ou nom d'utilisateur`, état de chargement `#loginSubmitBtn`, masquage de `#userGroups` après login et masquage de `#dashboardBtn` si l'utilisateur n'a pas le rôle `responsables`.
- [test_web_auth_phase2.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/tests/test_web_auth_phase2.py) : tests unitaires Phase 2.
- `.env` : ajout d'un `AUTH_SECRET_KEY` stable (non exposé) afin de préserver les sessions entre redémarrages.

---

## 4. Tests Exécutés et Résultats

### A. Tests automatisés (`pytest` & `ruff`)
- `pytest tests/test_phase17_auth_ui.py tests/test_security_governance.py tests/test_web_auth_phase2.py -q` : **21 tests passés, 0 échec**.
  - Couvre : login email valide, mot de passe incorrect (`401`), email inconnu (`401`), compte désactivé (`401`), token expiré, logout + révocation (`401`), CSRF invalide (`403`), non authentifié avec `DEMO_MODE=false` (`401`), RBAC (`techniciens_stockage` / `lecteurs` -> `403`, `responsables` -> `200`), exigence `AUTH_SECRET_KEY` en `production`/`staging`, éléments UI.
- `ruff check app/core/auth_store.py tests/test_web_auth_phase2.py` : **All checks passed!**

### B. Tests réels Docker + PostgreSQL + Persistance (`http://127.0.0.1:8015`)
1. `POST /api/login` (`tech_demo@maintidoc.local`) -> **HTTP 200**, cookie `maintidoc_session` (`HttpOnly`) + `csrf_token`.
2. PostgreSQL `users` (`3` comptes) et `sessions` (`1` session active) vérifiés via `psql`.
3. `GET /api/me` avant redémarrage -> `tech_demo` (`auth_method=jwt`).
4. `docker restart maintidoc-api` -> `GET /api/me` avec le même cookie -> **`tech_demo` (`auth_method=jwt`)** (session persistée).
5. `docker compose --profile app up -d --no-deps --force-recreate api` -> `GET /api/me` avec le même cookie -> **`tech_demo` (`auth_method=jwt`)** (session persistée après recréation du conteneur).
6. `GET /api/feedback/dashboard` avec `tech_demo` -> **HTTP 403** (RBAC préservé).
7. `POST /api/logout` avec `X-CSRF-Token` -> `logged_out` ; réutilisation de l'ancien cookie sur `GET /api/me` -> **HTTP 401** (révocation persistante confirmée).

---

## 5. État de Telegram, RBAC et RAG

- **Telegram (`maintidoc-telegram-bot`) :** `healthy`, `DEMO_MODE` préservé en `development` pour ne pas casser le bot.
- **RBAC :** rôles inchangés (`techniciens_stockage`, `responsables`, `lecteurs`) ; aucune permission ajoutée sur le Dashboard Qualité & Feedbacks.
- **RAG / Ollama :** non modifiés (`POST /api/ask` avec `qwen2.5:3b` validé précédemment en `147,99 s` avec 3 citations).
