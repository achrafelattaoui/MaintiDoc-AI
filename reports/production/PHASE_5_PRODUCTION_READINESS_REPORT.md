# Phase 5 — Rapport de Préparation à la Production de MaintiDoc AI

**Date :** 2026-12-24  
**Verdict :** `PASS WITH CONDITIONS`

---

## 1. Sauvegardes Préalables

- `.env` sauvegardé dans `backups/.env.pre_phase5.bak`.
- Base PostgreSQL `maintidoc` sauvegardée dans `backups/maintidoc_pre_phase5.sql` (`pg_dump` code `0`).

---

## 2. Traitement des 3 Conditions de la Phase 4

### Condition 1 — Configuration production sécurisée
- `.env` mis à jour (sans exposer les secrets) :
  - `ENVIRONMENT=production`
  - `DEMO_MODE=false`
  - `AUTH_SECRET_KEY` (64 caractères hexadécimaux)
  - `MCP_APPROVAL_SECRET` (64 caractères hexadécimaux)
  - `POSTGRES_PASSWORD` fort généré aléatoirement et appliqué dans PostgreSQL via `ALTER USER maintidoc_user WITH PASSWORD ...`
  - `AUTH_USERS_JSON` synchronisé avec les 3 comptes existants (`tech_demo`, `resp_demo`, `lecteur_demo`)
  - `MAINTIDOC_API_USERNAME=tech_demo` + mot de passe pour le service `telegram_bot`
  - `COOKIE_SECURE=false` explicitement configuré pour la validation locale HTTP (`http://127.0.0.1:8015`) ; transmis via [docker-compose.yml](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/docker-compose.yml#L42) et [config.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/core/config.py#L54-L60) (revient automatiquement à `True` en `production` dès que `COOKIE_SECURE` est retiré derrière HTTPS).
- [api_client.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/telegram_bot/api_client.py#L94-L101) : lorsqu'une session authentifiée (`username`) est utilisée, `user_id` n'est plus surchargé dans le payload `/api/ask` afin de respecter le contrôle anti-usurpation serveur.

### Condition 2 — Externalisation JS inline et Content-Security-Policy
- [index.html](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/templates/index.html) : suppression de tous les attributs `onclick=`, `onsubmit=`, `onchange=` et du bloc `<script>` inline.
- [app.js](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/static/app.js) : nouveau module regroupant la logique UI et les écouteurs `addEventListener`.
- [main.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/main.py#L97-L110) : ajout de l'en-tête `Content-Security-Policy` (`default-src 'self'; script-src 'self'; ...`).

### Condition 3 — `pip-audit` et intégration CI
- `pip-audit` installé dans `.venv` ; mise à jour de `pip`, `filelock` (`4.3.0`) et `transformers` (`5.25.0`), réduisant les vulnérabilités détectées de **52 (5 paquets)** à **9 (2 paquets)** :
  - `orjson 3.13.0` (4 CVE `PYSEC-2026-4403..4406`, sans version corrective publiée sur PyPI).
  - `pillow 13.0.0` (`CVE-2026-137940`, sans version corrective publiée sur PyPI).
- CI créée dans [ci.yml](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/.github/workflows/ci.yml) exécutant `ruff check`, `pytest -m "not integration"` et `pip-audit --strict`.

---

## 3. Résultats des Tests Réels en Mode Production (`http://127.0.0.1:8015`)

| Test | Résultat |
|---|---|
| `GET /api/me` et `POST /api/ask` sans authentification (`DEMO_MODE=false`) | **`401 Unauthorized`** (`UNAUTH_BLOCKED=401`) |
| `GET /` (CSP `script-src 'self'`, 0 `onclick=`/`onsubmit=`/`onchange=`, `/static/app.js` `200`) | **PASS** (`CSP_AND_EXTERNAL_JS=ok`) |
| `GET /health` et `GET /ready` (avec nouveau mot de passe PostgreSQL) | **PASS** (`HEALTH_READY_PG=ok`) |
| `POST /api/login` (`tech_demo@maintidoc.local`) + `GET /api/feedback/dashboard` | **`200`** login / **`403`** dashboard |
| `POST /api/ask` authentifié (`Quel est le sens de AL-01 ?`, `use_mock=false`, Ollama `qwen2.5:3b`) | **`200`**, `status=answered`, **`3` citations** |
| `POST /api/login` (`resp_demo@maintidoc.local`) + `GET /api/feedback/dashboard` | **`200`** (`RESP_DASHBOARD=200`) |
| `maintidoc-telegram-bot` authentifié -> `POST http://api:8000/api/ask` (`Quel est le sens de AL-01 ?`) | **`answered`**, **`3` citations** (`TG_AUTH_RAG=answered 3`) |
| `pytest` (`test_phase17_auth_ui`, `test_security_governance`, `test_web_auth_phase2`, `test_web_auth_phase3_e2e`, `test_telegram_bot`) | **55/55 réussis** (`54/55` dans `task-6459` + `2/2` dans `task-6470` après ajustement de `test_phase17_auth_ui.py`) |

---

## 4. Verdict et Conditions Restantes pour Déploiement Public

**Verdict : `PASS WITH CONDITIONS`**

Conditions restantes avant exposition réseau externe :
1. **TLS / Reverse Proxy :** déployer derrière HTTPS et supprimer `COOKIE_SECURE=false` dans `.env` afin que les cookies `maintidoc_session` et `maintidoc_csrf` portent l'attribut `Secure`.
2. **Suivi CVE amont :** mettre à jour `orjson` et `pillow` dès publication de versions correctives (et utiliser `--ignore-vuln` temporaire dans `pip-audit` si nécessaire en CI).
