# PHASE 18 — Rapport d'Intégration et Diagnostic Telegram (`@MaintiDocAI_bot`)

**Date :** 2026-12-24  
**Verdict final :** **`PASS WITH CONDITIONS`** *(Implémentation, tests automatisés `17/17`, `ruff`, Docker `maintidoc-telegram-bot:phase18` et test live `MaintiDocApiClient` validés ; tests réels depuis Telegram bloqués par l'inspection SSL Fortinet du réseau actuel.)*

---

## 1. Diagnostic des deux blocages constatés (Phases A, B, C)

### Problème 1 — Certificat SSL (`SEC_E_UNTRUSTED_ROOT 0x80090325`)
- **Preuve :** `curl.exe -I https://api.telegram.org` échoue avec `schannel: SEC_E_UNTRUSTED_ROOT (0x80090325) - The certificate chain was issued by an authority that is not trusted.`
- **Cause exacte :** Le pare-feu du réseau local (**Fortinet `FGT70FTK22073350`**) intercepte le trafic TLS vers `api.telegram.org` et présente un certificat signé par sa propre AC. L'inspection de `Cert:\LocalMachine\Root` et `Cert:\CurrentUser\Root` confirme que **le certificat racine Fortinet est absent du magasin Windows** (ainsi que de `certifi` / Docker).
- **Sécurité respectée :** Aucun contournement (`verify=False`, `curl -k`) n'a été ajouté.

### Problème 2 — Docker Compose (`no configuration file provided: not found`)
- **Cause exacte :** Les commandes `docker compose` ont été lancées depuis `C:\WINDOWS\system32` au lieu du dossier réel du projet **`C:\Users\USER\Downloads\projet_MAINTiDOC`** (où `docker-compose.yml`, `telegram_bot/` et `reports/phase18/` existent).
- **Vérification Docker depuis le bon dossier :**
  - `docker compose config --quiet` -> `exit code 0`
  - `docker compose --profile app ps -a` -> aucun conteneur `api`/`telegram_bot` actif via Compose (seul `maintidoc-postgres` tourne sur `127.0.0.1:5433->5432/tcp`).
  - `docker run --rm maintidoc-telegram-bot:phase18 id` -> `uid=10001(maintidoc) gid=10001(maintidoc)`.

---

## 2. Tests exécutés et résultats réels

| Test | Résultat | Preuve |
|---|---|---|
| `pytest tests/telegram/test_telegram_bot.py -v` | **PASS** | `17 passed in 1.09s` (inclut `/id`, allowlist, rate limit, split `4096`) |
| `ruff check telegram_bot/ tests/telegram/ --select E,F,W --ignore E501` | **PASS** | `All checks passed!` |
| Test live `MaintiDocApiClient` (`http://127.0.0.1:8014`, `"Quel est le sens de AL-01 ?"`) | **PASS** | `LIVE_HEALTH: True`, `LIVE_STATUS: answered`, `2` citations (`SAN-MAN-001` p.5) |
| Connexion `https://api.telegram.org` (`curl.exe`, `.venv`, Docker) | **FAIL (Réseau)** | `SEC_E_UNTRUSTED_ROOT` / `CERTIFICATE_VERIFY_FAILED` (Fortinet `FGT70FTK22073350`) |
| Tests réels sur `@MaintiDocAI_bot` (`/start`, `/help`, `/id`, `/status`, `AL-01`, professeur) | **NON EXÉCUTÉS** | Bloqués tant que la connexion TLS à `api.telegram.org` échoue |

---

## 3. Actions manuelles restantes pour finaliser

1. **Se placer dans le dossier du projet** avant toute commande Docker :
   ```powershell
   cd C:\Users\USER\Downloads\projet_MAINTiDOC
   ```
2. **Débloquer TLS vers `api.telegram.org`** (sans désactiver SSL) :
   - Soit utiliser un **partage de connexion mobile / réseau sans inspection Fortinet**,
   - Soit obtenir et installer le **certificat racine officiel Fortinet** auprès de l'administrateur réseau.
3. **Démarrer une seule instance du bot :**
   ```powershell
   # Option Docker :
   docker compose --profile app up -d
   # Ou Option locale (si FastAPI tourne sur 8014) :
   $env:MAINTIDOC_API_URL="http://127.0.0.1:8014"; .venv\Scripts\python.exe -m telegram_bot.main
   ```
4. **Configurer la liste blanche :** envoyer `/id` à `https://t.me/MaintiDocAI_bot` (vous + professeur), renseigner `TELEGRAM_ALLOWED_USER_IDS=ID1,ID2` dans `.env`, redémarrer le bot et tester `"Quel est le sens de AL-01 ?"`.


---

## 6. Mise à jour — Correction du contrôle d'accès Telegram (2026-12-24)

### Cause exacte identifiée
1. **Conteneur non recréé après modification de `.env` :** le conteneur `maintidoc-telegram-bot` avait été démarré avant l'ajout de l'identifiant dans `.env`, si bien que la variable `TELEGRAM_ALLOWED_USER_IDS` injectée dans le conteneur était vide (`COUNT=0`).
2. **Messages `/start` et `/help` pour utilisateurs non autorisés :** ils retournaient `UNAUTHORIZED_MESSAGE` sans indiquer l'usage de `/id`.
3. **Journalisation des identifiants :** `telegram_bot/handlers.py` journalisait `user_id` en clair lors des tentatives refusées ou erreurs inattendues.

### Corrections appliquées
- [handlers.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/telegram_bot/handlers.py) :
  - Ajout de `UNAUTHORIZED_HELP_MESSAGE` sur `/start` et `/help` pour expliquer comment obtenir son identifiant via `/id` sans donner accès au RAG ni à FastAPI.
  - Conservation de `/id` accessible aux utilisateurs autorisés comme non autorisés, sans appel FastAPI.
  - Conservation du principe **Default Deny** sur `/status`, `/reset` et les questions texte RAG.
  - Ajout de `_mask_user_id()` pour masquer les identifiants numériques dans les logs (`***XXX`).
- [test_telegram_bot.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/tests/telegram/test_telegram_bot.py) :
  - Ajout des tests `test_22` à `test_25` couvrant `/id` (autorisé/non autorisé), `/start` et `/help` (non autorisé), `/status` (autorisé/non autorisé), question RAG (autorisé/non autorisé) et masquage des identifiants dans les logs.
- **Redéploiement du conteneur :** reconstruction et recréation de `maintidoc-telegram-bot` ; vérification dans le conteneur : `TELEGRAM_ALLOWED_USER_IDS` chargée (`COUNT=1`, aucun avertissement de liste blanche vide au démarrage).

### Résultats des tests
- **Tests automatisés (`pytest tests/telegram/test_telegram_bot.py`) :** **21 tests passés, 0 échec** (`21 passed`).
- **Tests réels Telegram (`@MaintiDocAI_bot`) :** prêts à être validés en direct par l'utilisateur (`/start`, `/id`, `/status`, `Quel est le sens de AL-01 ?`).


---

## 7. Mise à jour — Connexion Ollama & Cache HF hors ligne dans Docker (2026-12-24)

### Modifications apportées dans `docker-compose.yml`
- [docker-compose.yml](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/docker-compose.yml#L50-L67) :
  - `OLLAMA_BASE_URL: ${DOCKER_OLLAMA_BASE_URL:-http://host.docker.internal:11434}` pour le service `api` (sans modifier `.env`, préservant `127.0.0.1:11434` pour Uvicorn local sur l'hôte).
  - Montage en lecture seule du cache Hugging Face local : `C:/Users/USER/.cache/huggingface:/home/maintidoc/.cache/huggingface:ro` (le volume `maintidoc_hf_cache` a été conservé intact).
  - Activation de `HF_HUB_OFFLINE: "1"` et `TRANSFORMERS_OFFLINE: "1"`.

### Résultats des vérifications après recréation de `maintidoc-api`
- **Conteneur `maintidoc-api` :** `healthy`, `OLLAMA_BASE_URL=http://host.docker.internal:11434`, `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`.
- **Cache local monté (`:ro`) :** `/home/maintidoc/.cache/huggingface/hub/models--BAAI--bge-m3` et `models--sentence-transformers--clip-ViT-B-32` accessibles.
- **Volume `maintidoc_hf_cache` :** conservé intact.
- **Ollama depuis `maintidoc-api` (`/api/tags`) :** `HTTP 200`.
- **`/health` et `/ready` :** `HTTP 200` (`{"status":"ok",...}` et `{"status":"ready","postgres":"connected"}`).
- **Test réel `POST /api/ask` (`use_mock=false`, `Quel est le sens de AL-01 ?`) :**
  - `STATUS=answered`, `CITATIONS=3` (`SAN-MAN-001` p.5 : `page_05_text`, `p05_table_01`, `p05_table_01_row_01`).
  - Durée à froid : `147,99 s` ; trafic réseau du conteneur `NET=69kB / 52.5kB` (aucun téléchargement HF).

### Verdict actuel
- **`PENDING LIVE TELEGRAM TEST`** : l'API Docker + RAG + BGE-M3/CLIP hors ligne + Ollama local est validée sur `POST /api/ask` ; il reste à exécuter la question `Quel est le sens de AL-01 ?` directement dans `@MaintiDocAI_bot` sur Telegram pour prononcer le `PASS` final.
