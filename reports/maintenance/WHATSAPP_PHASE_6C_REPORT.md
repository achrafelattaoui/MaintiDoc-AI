# MaintiDoc AI — Rapport Phase 6C : Intégration WhatsApp Meta Sandbox

**Date :** 2026-12-24  
**Verdict :** `BLOCKED` *(Infrastructure locale et tests unitaires `9/9` prêts ; bloqué uniquement sur les 5 identifiants Meta Sandbox dans `.env` et l'autorisation de démarrer le tunnel HTTPS temporaire)*

---

## 1. Audit Préalable (Sans Modification)

| Composant | État vérifié | Détails |
|---|---|---|
| **`maintidoc-api`** | **Healthy** | `Up About an hour (healthy)`, `127.0.0.1:8015->8000/tcp`, `/health` & `/ready` HTTP 200 |
| **`maintidoc-postgres`** | **Opérationnel** | `Up 3 hours`, `127.0.0.1:5433->5432/tcp`, `postgres: connected` |
| **`maintidoc-telegram-bot`** | **Healthy** | `Up 2 hours (healthy)` (aucune perturbation) |
| **Ollama local** | **Opérationnel** | `http://127.0.0.1:11434/api/tags` -> `HTTP 200` (`qwen2.5:3b`, `qwen2.5:3b-maintidoc-ft`) |
| **`whatsapp_bot`** | **Non démarré** | Service configuré dans `docker-compose.yml` (`127.0.0.1:8090:8090`, non-root `10001`), en attente des variables Meta |
| **Tests unitaires `whatsapp_bot`** | **PASS (`9/9`)** | `pytest tests/whatsapp/test_whatsapp_bot.py -q` (`0` échec) |
| **`.env` dans Git** | **Protégé** | `git ls-files .env` vide (non suivi par Git) |
| **Variables Meta dans `.env`** | **Absentes (`5/5`)** | `WHATSAPP_ACCESS_TOKEN`, `META_APP_SECRET`, `WHATSAPP_VERIFY_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_ALLOWED_NUMBERS` = `ABSENT` |
| **Tunnel `cloudflared` (hôte)** | **Non installé** | `CLOUDFLARED=NOT_INSTALLED` *(Note : l'image Docker `cloudflare/cloudflared:latest` est déjà présente localement)* |

---

## 2. Procédure Meta Sandbox (Action Manuelle — Sans Numéro Personnel)

1. Ouvrir **Meta for Developers** -> votre App (type *Business*) -> **WhatsApp > API Setup**.
2. Utiliser **exclusivement le numéro de test Meta Sandbox** fourni par Meta (ne pas lier votre numéro personnel `+212`).
3. Relever / définir localement dans `.env` (sans jamais coller les secrets dans le chat) :
   - `WHATSAPP_PHONE_NUMBER_ID` (affiché sous le numéro de test Meta)
   - `WHATSAPP_ACCESS_TOKEN` (jeton d'accès temporaire Sandbox)
   - `META_APP_SECRET` (*Paramètres de l'app > Général > Clé secrète*)
   - `WHATSAPP_VERIFY_TOKEN` (chaîne aléatoire >= 32 caractères que vous choisissez)
   - `WHATSAPP_ALLOWED_NUMBERS` (numéro de test autorisé dans la liste des destinataires Sandbox Meta)

---

## 3. État et Procédure du Tunnel HTTPS Temporaire

- `cloudflared` n'est pas installé sur Windows (`NOT_INSTALLED`), et **aucune installation automatique n'a été effectuée**.
- **Méthodes recommandées (uniquement après votre autorisation) :**
  - *Option A (sans installation sur C:) :* lancer l'image Docker `cloudflare/cloudflared:latest` déjà présente localement en ciblant uniquement `http://host.docker.internal:8090` (ou `127.0.0.1:8090`).
  - *Option B (Windows) :* `winget install Cloudflare.cloudflared`, puis `cloudflared tunnel --url http://127.0.0.1:8090`.
- **Périmètre exposé :** uniquement `/webhook/whatsapp` sur `127.0.0.1:8090` (jamais PostgreSQL `5433`, Ollama `11434`, FastAPI `8015`, ni Docker API).

---

## 4. Configuration Webhook Meta Attendue

Une fois `maintidoc-whatsapp-bot` démarré et le tunnel HTTPS actif :
- **Callback URL :** `https://<sous-domaine-tunnel>/webhook/whatsapp`
- **Verify Token :** valeur de `WHATSAPP_VERIFY_TOKEN` dans `.env`
- **Vérifications actives :** `GET /webhook/whatsapp`, `POST /webhook/whatsapp` avec `X-Hub-Signature-256`, déduplication `message.id`, rate limit et allowlist Default Deny.
- **Abonnement webhook :** activer le champ **`messages`**.

---

## 5. Blocages, Actions Restantes et Verdict

- **Blocages :**
  1. Les 5 variables Meta Sandbox sont absentes de `.env`.
  2. Le tunnel HTTPS temporaire n'est ni installé ni autorisé au démarrage.
  3. Aucun échange réel avec le numéro de test Meta Sandbox n'a donc pu être exécuté à ce stade.
- **État de Telegram et MaintiDoc AI :** `maintidoc-api`, `maintidoc-postgres` et `maintidoc-telegram-bot` sont tous opérationnels et intacts.
- **Verdict : `BLOCKED`** (prêt à passer aux tests réels Meta Sandbox dès que vous aurez renseigné les 5 variables dans `.env` local et autorisé le lancement du tunnel temporaire).
