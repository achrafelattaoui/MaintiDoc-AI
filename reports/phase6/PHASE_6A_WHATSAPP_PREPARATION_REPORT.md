# PHASE 6A — Audit et Préparation de l'Intégration WhatsApp de MaintiDoc AI

**Date :** 2026-12-24  
**Mode :** Audit et préparation uniquement (aucune modification applicative, `.env`, `docker-compose.yml`, Meta ou iPhone)  
**Verdict :** `PASS WITH CONDITIONS` *(Architecture prête et compatible ; la réutilisation du numéro personnel en coexistence dépend de la vérification d'éligibilité dans Meta Business Portfolio et du risque lié à l'absence de sauvegarde iCloud)*

---

## 1. État Réel de l'Architecture

L'infrastructure existante de MaintiDoc AI (validée en Phase 5) fournit déjà toutes les briques backend nécessaires pour un canal WhatsApp :

- **API FastAPI (`maintidoc-api`, port interne `8000`, hôte `127.0.0.1:8015`) :**
  - `ENVIRONMENT=production`, `DEMO_MODE=false`.
  - Authentification JWT `HS256` en cookie `HttpOnly` (`maintidoc_session`) + protection CSRF double-submit (`X-CSRF-Token`) + persistance PostgreSQL (`users` et `sessions`).
  - Endpoint RAG unique : `POST /api/ask` (orchestré par LangGraph avec BGE-M3, CLIP ViT-B/32, PostgreSQL + pgvector et Ollama local `qwen2.5:3b`).
  - En-têtes de sécurité actifs (`Content-Security-Policy`, `X-Content-Type-Options`, `X-Frame-Options`, `Cache-Control: no-store` sur `/api/*`).
- **Base de données (`maintidoc-postgres`, port `127.0.0.1:5433`, volume `maintidoc_pgvector_data`) :** PostgreSQL 16 + pgvector, 8 migrations appliquées (`001` à `008`), isolation documentaire RBAC par `access_groups && user_groups`.
- **Service Telegram (`maintidoc-telegram-bot`) :** conteneur indépendant non-root (`UID/GID 10001`), Long Polling, communiquant avec FastAPI via `MaintiDocApiClient` (`POST /api/login` + `X-CSRF-Token` -> `POST /api/ask`).
- **Réseau Docker (`projet_maintidoc_default`) :** communication interne `http://api:8000` sans exposer PostgreSQL ni Ollama sur Internet.

**Conclusion d'audit :** Le client HTTP `telegram_bot/api_client.py` démontre exactement comment le futur service `whatsapp_bot/` doit appeler FastAPI (`POST /api/login` puis `POST /api/ask` avec `X-CSRF-Token`), mais `whatsapp_bot/` doit être un **service distinct** car Telegram fonctionne en **Long Polling** sortant alors que Meta WhatsApp Cloud API fonctionne en **Webhook HTTPS entrant** avec vérification `GET` et signature `X-Hub-Signature-256`.

---

## 2. Analyse de Compatibilité du Numéro Personnel (`+212` sur iPhone)

D'après la documentation officielle WhatsApp (`faq.whatsapp.com`) et Meta (`developers.facebook.com`) :

1. **Transfert WhatsApp Messenger -> WhatsApp Business App (sur le même iPhone) :**
   - Officiellement pris en charge directement dans l'application : lors de l'installation de **WhatsApp Business** sur le même iPhone, l'application détecte le numéro actif sur WhatsApp Messenger et transfère l'historique et les médias localement après vérification SMS et autorisation d'accès aux discussions (`Continue > Allow`), **sans nécessiter une restauration manuelle depuis iCloud**.
2. **Coexistence WhatsApp Business App + Meta Cloud API :**
   - Meta propose le mode **Coexistence** (*Onboard WhatsApp Business app users* via **Embedded Signup** avec `coex: true` / `featureType: 'whatsapp_business_app_onboarding'`), permettant d'utiliser simultanément l'application mobile WhatsApp Business et la Cloud API.
   - **Prérequis :** le numéro doit d'abord être actif sur **WhatsApp Business App** (pas WhatsApp Messenger) et rattaché à un **Meta Business Portfolio** éligible.
   - **Éligibilité Maroc (`+212`) :** le Maroc (`+212`) ne figure pas parmi les pays sous embargo/sanctions bloqués par Meta (Cuba, Iran, Corée du Nord, Syrie, Crimée/Donetsk/Louhansk), ni parmi les exceptions régionales documentées par les BSP pour la coexistence (comme `+234` Nigeria ou `+27` Afrique du Sud). Toutefois, la disponibilité effective de la coexistence dépend du type d'intégration (Embedded Signup / Tech Provider vs App Meta en self-service) et doit être vérifiée dans le portail Meta avant toute connexion.
3. **Attention — Enregistrement Cloud API standard (sans Coexistence) :**
   - Enregistrer directement un numéro sur WhatsApp Cloud API *hors mode Coexistence* **déconnecte et désactive** ce numéro sur l'application mobile WhatsApp Messenger / WhatsApp Business.

---

## 3. Risques Liés à la Sauvegarde iCloud Saturée

- **Absence de filet de sécurité externe :** bien que le transfert local Messenger -> WhatsApp Business sur iPhone ne requière pas de restauration iCloud, **aucune sauvegarde récente n'existe dans iCloud** en cas d'interruption, de plantage d'iOS, de manque d'espace local sur l'iPhone ou de suppression accidentelle d'application pendant la manipulation.
- **Risque irréversible :** si le transfert échoue ou si le numéro est connecté par erreur en Cloud API standard sans coexistence, les discussions personnelles non sauvegardées peuvent être perdues.
- **Alternatives sûres recommandées :**
  1. **Option A (Zéro risque pour les tests Phase 6B) :** utiliser le **numéro de test gratuit fourni par Meta** dans le tableau de bord Meta Developer App pour développer et valider toute la chaîne MaintiDoc AI sans toucher à votre iPhone.
  2. **Option B (Production dédiée sans risque) :** utiliser une **carte SIM / eSIM dédiée (`+212`)** pour MaintiDoc AI, en laissant votre WhatsApp Messenger personnel intact.
  3. **Option C (Coexistence après sécurisation) :** libérer de l'espace iCloud (ou effectuer une sauvegarde chiffrée locale sur PC/Mac via iTunes/Finder) **avant** toute migration vers WhatsApp Business App, puis vérifier l'éligibilité Coexistence dans Meta.

---

## 4. Procédure de Migration Recommandée (Non Exécutée)

1. **Ne rien modifier sur l'iPhone pour la Phase 6B initiale** : valider d'abord le service `whatsapp_bot/` avec le numéro de test Meta.
2. Si utilisation du numéro personnel souhaitée ensuite :
   - Effectuer impérativement une sauvegarde complète (iCloud après libération d'espace ou sauvegarde locale chiffrée sur ordinateur).
   - Mettre à jour WhatsApp Messenger, installer WhatsApp Business sur le même iPhone, transférer localement les discussions.
   - Vérifier dans Meta Business Portfolio / Embedded Signup que le mode **Coexistence** est bien actif avant de lier le numéro à la Cloud API.

---

## 5. Prérequis Meta WhatsApp Cloud API

Éléments à configurer côté portail Meta (tous les secrets stockés **uniquement** dans `.env`, jamais dans Git ni dans les logs) :

- **Meta Developer App** (type *Business*) avec produit **WhatsApp** ajouté.
- **Meta Business Portfolio** associé.
- **WhatsApp Business Account (`WABA`)** et **`WHATSAPP_PHONE_NUMBER_ID`**.
- **Access Token** (`WHATSAPP_ACCESS_TOKEN` — jeton système permanent en production).
- **App Secret** (`META_APP_SECRET` — utilisé exclusivement pour vérifier `X-Hub-Signature-256`).
- **Webhook Verification Token** (`WHATSAPP_VERIFY_TOKEN` — chaîne aléatoire >= 32 caractères).
- **Permissions :** `whatsapp_business_management` et `whatsapp_business_messaging`.

---

## 6. Architecture Proposée (`whatsapp_bot/`)

```text
WhatsApp (iPhone)
  → Meta WhatsApp Cloud API
  → Tunnel HTTPS temporaire (cloudflared, uniquement vers whatsapp_bot:8090)
  → Conteneur Docker whatsapp_bot (non-root 10001, réseau projet_maintidoc_default)
      ├── GET  /webhook/whatsapp : vérification hub.mode=subscribe & hub.verify_token
      ├── POST /webhook/whatsapp : validation HMAC-SHA256 (X-Hub-Signature-256) sur raw body
      ├── Déduplication par message.id (TTL en mémoire)
      ├── Contrôle liste blanche WHATSAPP_ALLOWED_NUMBERS (Default Deny, E.164 normalisé)
      ├── Rate limiting par numéro (ex. 5 req/min)
      ├── Authentification vers FastAPI (POST /api/login + cookie + X-CSRF-Token)
      └── POST http://api:8000/api/ask -> LangGraph + RAG + Ollama local -> envoi réponse + citations via Graph API
```

- **Isolation :** aucune logique RAG dans `whatsapp_bot/` ; réutilisation stricte de `http://api:8000/api/ask`.
- **Hébergement HTTPS temporaire (tests) :** **Cloudflare Tunnel (`cloudflared tunnel --url http://127.0.0.1:8090`)** exposant **exclusivement** le port `8090` de `whatsapp_bot` (jamais PostgreSQL `5433`, Ollama `11434`, `maintidoc-api` `8015`, ni Docker Desktop).

---

## 7. Fichiers à Créer ou Modifier en Phase 6B

### Nouveaux fichiers (`whatsapp_bot/` et `tests/whatsapp/`)
- `whatsapp_bot/__init__.py`
- `whatsapp_bot/config.py` (validation stricte des secrets Meta, liste blanche, timeouts, rate limit)
- `whatsapp_bot/security.py` (validation `X-Hub-Signature-256` en temps constant `hmac.compare_digest` sur bytes bruts, vérification webhook `GET`, normalisation E.164, déduplication `message.id`, masquage des numéros dans les logs)
- `whatsapp_bot/api_client.py` (client HTTPX asynchrone vers FastAPI `/health`, `/api/login`, `/api/ask` avec CSRF)
- `whatsapp_bot/meta_client.py` (client HTTPX vers Meta Graph API `messages` avec découpage des messages longs `<= 4096` caractères et formatage des citations)
- `whatsapp_bot/main.py` (application FastAPI légère pour `/health` et `/webhook/whatsapp`)
- `whatsapp_bot/Dockerfile` & `whatsapp_bot/requirements.txt` (utilisateur non-root `maintidoc` UID/GID `10001`)
- `tests/whatsapp/test_whatsapp_bot.py`

### Fichiers existants à adapter (Phase 6B uniquement)
- `docker-compose.yml` : ajout du service `whatsapp_bot` (profil `["app", "prod", "whatsapp"]`, `127.0.0.1:8090:8090`, mémoire limitée à `512M`, `depends_on: api: condition: service_healthy`).
- `.env.example` : ajout des variables documentées (valeurs vides/placeholders) `WHATSAPP_ACCESS_TOKEN`, `META_APP_SECRET`, `WHATSAPP_VERIFY_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_ALLOWED_NUMBERS`, `WHATSAPP_API_VERSION`.

---

## 8. Plan de Sécurité

1. **Validation HMAC obligatoire :** rejeter en `403` toute requête `POST` dont l'en-tête `X-Hub-Signature-256` est absent ou invalide (calcul sur les bytes bruts avant parsing JSON).
2. **Default Deny :** si `WHATSAPP_ALLOWED_NUMBERS` est vide, bloquer tous les numéros entrants avant tout appel à FastAPI/RAG.
3. **Anti-spoofing :** ne jamais utiliser un identifiant transmis dans le texte du message comme preuve d'identité ; authentifier le service auprès de FastAPI via `MAINTIDOC_API_USERNAME` / `MAINTIDOC_API_PASSWORD` + CSRF.
4. **Confidentialité logs :** ne jamais journaliser `WHATSAPP_ACCESS_TOKEN`, `META_APP_SECRET`, `WHATSAPP_VERIFY_TOKEN` ni les numéros complets (masquage `+212***XXX`).
5. **Surface d'exposition minimale :** le tunnel HTTPS pointe uniquement vers `127.0.0.1:8090` (`/webhook/whatsapp`) ; PostgreSQL et Ollama restent strictement locaux.

---

## 9. Plan de Tests (Phase 6B)

1. **Tests unitaires automatisés (`pytest`) :**
   - Vérification `GET /webhook/whatsapp` (token valide -> `200` + `hub.challenge`, token invalide -> `403`).
   - Validation `POST` avec signature `X-Hub-Signature-256` valide (`200`) vs absente/altérée (`403`).
   - Liste blanche : numéro autorisé -> appel `/api/ask` ; numéro non autorisé -> bloqué avant FastAPI.
   - Déduplication : même `message.id` rejoué -> ignoré (pas de double appel RAG).
   - Message vide / non-texte -> géré proprement sans crash.
   - Réponse RAG avec citations + découpage intelligent des réponses longues (`> 4096` caractères).
   - Gestion timeout Ollama / erreur FastAPI (`500`/`503`).
   - Isolation entre utilisateurs et masquage des secrets/numéros dans les logs.
2. **Tests d'intégration Docker :**
   - Redémarrage `docker compose` : `maintidoc-postgres`, `maintidoc-api`, `maintidoc-telegram-bot` et `maintidoc-whatsapp-bot` tous `healthy` simultanément.
3. **Tests réels Meta (uniquement après configuration des identifiants Meta et tunnel HTTPS) :**
   - Envoi de `Quel est le sens de AL-01 ?` depuis WhatsApp vers le numéro Meta (numéro de test Meta recommandé en premier) et vérification de la réponse RAG + citations reçue sur WhatsApp.

---

## 10. Verdict Phase 6A

**Verdict : `PASS WITH CONDITIONS`**

- **Prêt :** architecture MaintiDoc AI, FastAPI JWT/CSRF/RBAC, Docker et plan d'implémentation `whatsapp_bot/` entièrement validés en lecture seule.
- **Conditions avant de lier votre numéro personnel :** (1) sauvegarder l'iPhone hors iCloud saturé avant tout transfert vers WhatsApp Business App, (2) vérifier l'éligibilité effective de la Coexistence dans Meta (ou démarrer en Phase 6B avec le numéro de test Meta / une SIM dédiée pour zéro risque).

**En attente de votre autorisation explicite pour démarrer la Phase 6B (développement de `whatsapp_bot/`).**
