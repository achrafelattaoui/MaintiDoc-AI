# Audit de l'Authentification Web — MaintiDoc AI (Phase 1, Lecture Seule)

**Date :** 2026-12-24  
**Périmètre :** Frontend (`index.html`, `auth.js`), Backend FastAPI (`app/main.py`, `app/core/auth.py`, `app/core/config.py`), Persistance PostgreSQL (`db/migrations/`), Tests (`tests/test_phase17_auth_ui.py`, `tests/test_security_governance.py`).

---

## 1. État actuel de l'authentification

L'architecture d'authentification Web est déjà implémentée autour d'un schéma **JWT HS256 en cookie `HttpOnly` + protection CSRF double-submit + PBKDF2-HMAC-SHA256 + RBAC côté serveur**.

- **Mode actif par défaut (`.env` / `config.py`) :** `ENVIRONMENT=development`, `DEMO_MODE=True` (défaut Pydantic), `AUTH_USERS_JSON` non défini.
- **Conséquence :** au chargement de `/`, `GET /api/me` renvoie `demo_operator` (`techniciens_stockage`, `auth_method="demo"`). La connexion explicite reste accessible via le bouton **Connexion** (`#authLoginBtn` -> `#loginModal`) avec les comptes dev (`tech_demo`, `resp_demo`, `lecteur_demo`).

---

## 2. Fonctionnalités opérationnelles

1. **Page Login & intégration frontend** ([index.html](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/templates/index.html#L289-L311), [auth.js](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/static/auth.js)) :
   - Modale `#loginModal` (`#loginUsername`, `#loginPassword`, `#loginError`), badge `#authUserBadge`, boutons `#authLoginBtn` / `#authLogoutBtn`.
   - Ouverture automatique de `#loginModal` si `/api/me` retourne `401` (lorsque `DEMO_MODE=false`).
2. **Endpoints FastAPI** ([app/main.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/main.py#L323-L404)) :
   - `POST /api/login` : protection anti brute-force (`5` échecs / `60 s` par `ip:username`), vérification PBKDF2, émission JWT + cookies, journalisation d'audit.
   - `POST /api/logout` : protégé par `_auth_user_dep` (CSRF requis), révocation du `jti`, suppression des cookies.
   - `GET /api/me` : protégé par `_auth_user_read_dep`, retourne `user_id`, `user_groups`, `auth_method`, `demo_mode`.
3. **Vérification mot de passe** ([app/core/auth.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/core/auth.py#L72-L163)) :
   - `PBKDF2-HMAC-SHA256` (`310 000` itérations par défaut ; `100 000` pour les comptes démo) avec comparaison en temps constant `hmac.compare_digest`.
4. **JWT HS256 & Cookies** ([app/core/auth.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/core/auth.py#L166-L283)) :
   - Signature `HS256`, TTL par défaut `3600 s` (`SESSION_TTL_SECONDS`), claims `sub`, `user_id`, `groups`, `user_groups`, `csrf`, `jti`, `iat`, `exp`.
   - Cookies `maintidoc_session` (`HttpOnly=True`, `SameSite=Lax`, `Secure=is_cookie_secure`) et `maintidoc_csrf` (`HttpOnly=False`, `SameSite=Lax`).
5. **Protection CSRF** ([app/core/auth.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/core/auth.py#L326-L339)) :
   - Double-submit vérifié contre le claim `csrf` du JWT sur `POST/PUT/PATCH/DELETE` avec cookie.
   - `auth.js`, `index.html` (`/api/ask`), `feedback.js` (`/api/feedback`), `audio.js` (`/api/audio/transcribe`) transmettent `X-CSRF-Token`.
6. **Protection des endpoints & RBAC** ([app/main.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/main.py#L475-L980)) :
   - Tous les endpoints métier (`/api/ask`, `/api/approve`, `/api/audio/transcribe`, `/api/documents/*`, `/api/images/*`, `/api/feedback*`) exigent `_auth_user_dep` ou `_auth_user_read_dep`.
   - `/api/feedback/dashboard` reste strictement limité au rôle `responsables` (`403` sinon).
   - `/api/ask` bloque la modification non autorisée de `user_groups` (`403`) et l'usurpation de `user_id` (`403`).
7. **Tests automatisés existants** :
   - `pytest tests/test_phase17_auth_ui.py tests/test_security_governance.py -q` : **16 tests passés, 0 échec**.

---

## 3. Anomalies identifiées et causes exactes

| # | Anomalie | Cause exacte | Fichier(s) & fonction(s) |
|---|---|---|---|
| **A1** | **Aucune persistance des comptes ni des sessions en base PostgreSQL** | Les migrations (`001` à `007`) ne contiennent aucune table `users` ni `sessions` (6 tables seulement : `documents`, `text_chunks`, `image_items`, `tickets`, `approvals`, `user_feedback`). Les comptes viennent uniquement de `AUTH_USERS_JSON` ou des comptes dev en mémoire (`_get_dev_demo_users`). | `db/migrations/*.sql`, `app/core/auth.py` (`load_user_directory`) |
| **A2** | **Identifiant par `username` uniquement (pas d'email)** | `LoginRequest`, `load_user_directory()` et `#loginUsername` ("Nom d'utilisateur") indexent uniquement par `user_id` / `username`, sans champ `email`. | `app/templates/index.html` (`#loginUsername`), `app/core/auth.py` (`authenticate_user`) |
| **A3** | **Révocation de session (`_REVOKED_JTIS`) et anti-brute-force (`_FAILED_LOGINS`) volatils** | Stockés uniquement en mémoire Python (`set` / `dict` de module) : perdus au redémarrage d'Uvicorn/Docker et non partagés entre plusieurs workers. | `app/core/auth.py` (`_REVOKED_JTIS`, `_FAILED_LOGINS`, `revoke_session`) |
| **A4** | **Secret JWT éphémère en développement si `AUTH_SECRET_KEY` absent** | `_get_ephemeral_auth_secret()` génère un secret aléatoire par processus lorsque `AUTH_SECRET_KEY` n'est pas défini dans `.env` (constaté dans les warnings `pytest`). Tout redémarrage invalide les cookies existants. | `app/core/config.py` (`get_auth_secret`, `_get_ephemeral_auth_secret`) |
| **A5** | **Champ `Groupes (démo, sans authentification)` toujours visible après login** | `auth.js` (`renderAuthState`) met à jour `#authUserBadge` mais ne masque ni ne verrouille `#userGroups` lorsque `user.auth_method !== "demo"`, alors que le backend rejette (`403`) tout groupe non détenu par l'utilisateur authentifié. | `app/static/auth.js` (`renderAuthState`), `app/templates/index.html` (`#userGroups`) |
| **A6** | **`DEMO_MODE=True` actif par défaut** | `Settings.DEMO_MODE = True` sans surcharge `DEMO_MODE=false` dans `.env` : `/api/me` renvoie `demo_operator` sans authentification et n'affiche pas la fenêtre de connexion automatiquement. | `app/core/config.py` (`Settings.DEMO_MODE`), `.env` |

---

## 4. Corrections recommandées (non appliquées à ce stade)

1. **Secret stable hors production :** définir `AUTH_SECRET_KEY` (>= 32 caractères) dans `.env` pour éviter l'invalidation des sessions au redémarrage.
2. **UX cohérente après connexion :** dans `app/static/auth.js` (`renderAuthState`), masquer ou passer en lecture seule le champ `#userGroups` lorsque l'utilisateur est authentifié (`user.auth_method !== "demo"`), et rafraîchir l'état UI lors de la soumission/déconnexion.
3. **Persistance optionnelle si requise :** si des comptes persistants ou une liste de révocation multi-redémarrage sont souhaités en PostgreSQL, ajouter une migration dédiée (`users` / `revoked_sessions`) tout en conservant `AUTH_USERS_JSON` en fallback et sans modifier les rôles existants (`techniciens_stockage`, `responsables`, `lecteurs`).
4. **Support email (si souhaité pour le login) :** permettre la correspondance `email` ou `username` dans `authenticate_user()` sans casser les comptes existants.
5. **Mode authentifié strict :** pour imposer le Login à l'ouverture, passer `DEMO_MODE=false` dans `.env` (hors `DEMO_MODE` de démonstration).

---

## 5. Tests nécessaires après d'éventuelles corrections

1. **Tests unitaires existants :** `pytest tests/test_phase17_auth_ui.py tests/test_security_governance.py -q` (vérifier 0 régression sur login, CSRF, RBAC `/api/feedback/dashboard`, `/api/ask`, `/api/approve`).
2. **Tests UI / API end-to-end :**
   - `DEMO_MODE=false` -> `GET /api/me` retourne `401` et `#loginModal` s'ouvre.
   - `POST /api/login` avec identifiants valides -> `200`, cookies `maintidoc_session` (`HttpOnly`) et `maintidoc_csrf` posés, `#authUserBadge` mis à jour.
   - `POST /api/login` avec mauvais mot de passe -> `401`, puis `429` après 5 échecs.
   - `POST /api/ask` sans `X-CSRF-Token` -> `403` ; avec `X-CSRF-Token` -> `200`.
   - `GET /api/feedback/dashboard` avec `techniciens_stockage` -> `403` ; avec `responsables` -> `200`.
   - `POST /api/logout` -> `200`, `jti` révoqué, réutilisation de l'ancien cookie -> `401`.
