# Phase 4 — Audit Global de Sécurité de MaintiDoc AI

**Date :** 2026-12-24  
**Verdict :** `PASS WITH CONDITIONS` *(0 vulnérabilité Critical/High ; 4 points Medium documentés liés au mode démo dev, CSP et limites en mémoire mono-worker ; `pip-audit` non installé)*

---

## 1. Résumé Exécutif et Matrice de Criticité

| Niveau | Nombre | Synthèse |
|---|---:|---|
| **Critical** | **0** | Aucune vulnérabilité critique identifiée. |
| **High** | **0** | Aucune vulnérabilité haute identifiée. |
| **Medium** | **4** | `DEMO_MODE=True` actif en dev (pour démo/Telegram), absence d'en-tête `Content-Security-Policy`, compteurs rate-limit/quota en mémoire processus, absence de `pip-audit` dans `.venv`. |
| **Low** | **3** | `MCP_APPROVAL_SECRET` absent en dev (obligatoire en prod), mot de passe PostgreSQL dev sur `127.0.0.1:5433` (interdit en prod), 160 avertissements de style Ruff (`E501`/`I001`/`UP017`). |

---

## 2. Vérification des 12 Domaines de Sécurité

### 1. Authentification JWT, sessions, CSRF et RBAC
- **JWT HS256 & Secrets :** Signature HMAC-SHA256, vérification `alg == "HS256"` et `typ == "JWT"`, expiration `exp`, identifiant unique `jti`, `AUTH_SECRET_KEY` obligatoire en `production` et `staging` ([config.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/core/config.py#L125-L154)).
- **Persistance & Révocation :** Tables PostgreSQL `users` et `sessions` ([008_web_auth_users_sessions.sql](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/db/migrations/008_web_auth_users_sessions.sql)), révocation persistante sur `/api/logout`, vérification de `users.is_active`, limite à 10 sessions actives par utilisateur ([auth_store.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/core/auth_store.py)).
- **CSRF :** Double-submit cookie (`maintidoc_csrf` + header `X-CSRF-Token`) vérifié contre le claim `csrf` du JWT sur `POST/PUT/PATCH/DELETE`.
- **RBAC :** Rôles `techniciens_stockage`, `responsables`, `lecteurs` ; `/api/feedback/dashboard` strictement réservé à `responsables` (`403` sinon).

### 2. Sécurité des endpoints FastAPI
- Tous les endpoints métier (`/api/ask`, `/api/approve`, `/api/audio/transcribe`, `/api/documents/*`, `/api/images/*`, `/api/feedback*`, `/api/me`, `/api/logout`) exigent `_auth_user_dep` ou `_auth_user_read_dep`.
- En-têtes défensifs appliqués par `security_headers_middleware` ([app/main.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/main.py#L94-L102)) : `X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`, `Referrer-Policy: strict-origin-when-cross-origin`, `Cache-Control: no-store` sur `/api/*`.
- CORS désactivé par défaut (`CORS_ALLOWED_ORIGINS=""`).

### 3. Protection SQL Injection, XSS et OWASP
- **SQL Injection :** Scan statique sur `app/**/*.py` (`cur.execute(f...` / `execute(f"..."`) -> **0 occurrence**. Toutes les requêtes PostgreSQL utilisent des requêtes paramétrées (`%s`).
- **XSS :** Scan statique sur `index.html` et `app/static/*.js` -> `eval()` absent (`0` occurrence) ; les écritures DOM dynamiques utilisent `textContent` ou `esc()` (`d.textContent = s; return d.innerHTML`).
- **Anti-spoofing :** `/api/ask` bloque l'escalade de `user_groups` (`403`) et l'usurpation de `user_id` (`403`).

### 4. Mots de passe et secrets
- Hachage `PBKDF2-HMAC-SHA256` (`310 000` itérations par défaut dans `hash_password`, `100 000` pour les comptes dev) + comparaison en temps constant `hmac.compare_digest` ([auth.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/core/auth.py#L75-L100)).
- `.env` non suivi par Git ; aucun secret ou mot de passe en clair dans les logs.

### 5. Fichiers uploadés et documents PDF
- **Audio (`/api/audio/transcribe`) :** lecture bornée à `ASR_MAX_AUDIO_BYTES + 1` (`10 Mo` max -> `413`), validation du format et code langue `^[a-z]{2}$`, aucune persistance audio sur disque.
- **Images & PDF (`/api/images/{image_name}`, `/api/documents/{id}/pdf`) :** validation regex `_DOC_ID_RE` / `_ELEM_ID_RE`, `sanitize_filename()`, vérification `target.parent == images_dir` (anti path-traversal), contrôle RBAC PostgreSQL + registre documentaire avant service du fichier.

### 6. PostgreSQL et isolation des données
- Filtrage documentaire SQL côté serveur par `access_groups && user_groups` ; les documents non autorisés ne sont jamais transmis au LLM.
- Ports liés exclusivement à `127.0.0.1` (`127.0.0.1:5433->5432`).

### 7. Docker, réseaux, volumes et utilisateurs non-root
- [Dockerfile](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/Dockerfile) et [telegram_bot/Dockerfile](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/telegram_bot/Dockerfile) exécutent les processus sous l'utilisateur non-root **`maintidoc` (UID/GID `10001`)**.
- Ports exposés sur `127.0.0.1` uniquement (`8015`, `5433`).
- Cache Hugging Face monté en lecture seule (`:ro`) avec `HF_HUB_OFFLINE=1` et `TRANSFORMERS_OFFLINE=1`.

### 8. Intégration Telegram
- Contrôle d'accès par liste blanche numérique stricte (`TELEGRAM_ALLOWED_USER_IDS`, Default Deny), `/id` sans accès RAG, masquage des IDs dans les logs (`***XXX`), token absent des logs (`httpx`/`telegram` en `WARNING`).

### 9. Ollama et fonctionnement 100 % local des LLM
- Scan statique sur `app/`, `mcp_server/`, `telegram_bot/` : **0 référence** à OpenAI, Anthropic, Gemini, Groq ou Together.
- Inférence locale exclusive via Ollama (`http://host.docker.internal:11434`, `qwen2.5:3b`).

### 10. Logs, erreurs et exceptions
- Audit logging JSONL avec rétention (`enforce_audit_retention()`) et `redact_sensitive_text()` sur les erreurs d'upload/ASR.

### 11. Dépendances Python
- Dépendances déclarées dans [pyproject.toml](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/pyproject.toml) : `fastapi>=0.115.0`, `uvicorn[standard]>=0.32.0`, `pydantic>=2.9.0`, `psycopg[binary]>=3.2.0`, `python-multipart>=0.0.37`.
- **Condition :** `pip-audit` n'est pas installé dans `.venv` ; aucun scan CVE automatisé n'a donc pu être exécuté sur les paquets installés.

### 12. Non-régression fonctionnelle
- **`pytest -m "not integration" -q --tb=short` :** **191 tests passés, 0 échec, 0 ignoré** (`100 %`).

---

## 3. Constats Classés par Criticité (sans vulnérabilité Critical/High)

- **Medium M1 (`DEMO_MODE=True` en dev) :** Requis actuellement pour la démo et `telegram_bot`. À désactiver impérativement (`DEMO_MODE=false`) avant mise en production (bloqué automatiquement si `ENVIRONMENT=production|staging`).
- **Medium M2 (Absence de `Content-Security-Policy`) :** Ajouter un en-tête CSP après externalisation des `onclick=` inline de `index.html`.
- **Medium M3 (Rate-limiter login & quota en mémoire) :** Valide en mono-worker actuel ; à migrer vers PostgreSQL/Redis en cas de déploiement multi-workers.
- **Medium M4 (Scan CVE `pip-audit`) :** Exécuter `pip-audit` dans l'environnement CI/build avant livraison finale.
- **Low L1–L3 :** Définir `MCP_APPROVAL_SECRET` et un mot de passe PostgreSQL fort lors du passage en production ; nettoyer les 160 avertissements de style Ruff (`E501`, `I001`, `UP017`).

---

## 4. Verdict Final

**Verdict : `PASS WITH CONDITIONS`**

Toutes les protections critiques (JWT/CSRF/RBAC, SQLi, XSS, path traversal, non-root Docker, LLM 100 % local, et **191/191 tests `pytest`**) sont validées sans aucune vulnérabilité `Critical` ni `High`. Le passage en `PASS` absolu pour une mise en production suppose uniquement d'appliquer les conditions opérationnelles de production (`ENVIRONMENT=production`, `DEMO_MODE=false`, `MCP_APPROVAL_SECRET` défini, mot de passe PostgreSQL fort, et exécution d'un scan `pip-audit` en CI).
