# PHASE 6C — Rapport des Tests Réels WhatsApp Meta Cloud API

**Date :** 2026-12-24  
**Verdict :** `FAIL` *(Tests réels Meta non exécutables en l'état : prérequis manuels Meta Sandbox et tunnel HTTPS absents — aucun résultat simulé)*

---

## 1. Architecture Cible Testée / À Tester

```text
Meta WhatsApp Cloud API (Numéro de test Sandbox)
  → Tunnel HTTPS temporaire (cloudflared → 127.0.0.1:8090)
  → maintidoc-whatsapp-bot (Docker non-root UID 10001)
  → maintidoc-api (FastAPI, JWT/CSRF, LangGraph + RAG)
  → Ollama local (qwen2.5:3b) + maintidoc-postgres
```

- **État actuel de l'infrastructure locale :**
  - `maintidoc-postgres` : opérationnel (`5433`).
  - `maintidoc-api` : `healthy` (`127.0.0.1:8015`, `ENVIRONMENT=production`, `DEMO_MODE=false`).
  - `maintidoc-telegram-bot` : `healthy` (non perturbé).
  - `whatsapp_bot/` : validé en Phase 6B (9/9 tests unitaires + conteneur Docker synthétique `healthy`).

---

## 2. Prérequis Vérifiés et Blocages Constatés

| Prérequis | État constaté | Impact |
|---|---|---|
| Variables Meta dans `.env` (`WHATSAPP_ACCESS_TOKEN`, `META_APP_SECRET`, `WHATSAPP_VERIFY_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_ALLOWED_NUMBERS`) | **Absentes (`WA_ENV_COUNT=0`)** | Impossible de démarrer `maintidoc-whatsapp-bot` avec une identité Meta Sandbox réelle. |
| Outil de tunnel HTTPS temporaire (`cloudflared` / `ngrok`) | **Absent (`CLOUDFLARED_PATH=NOT_FOUND`)** | Impossible d'exposer `https://.../webhook/whatsapp` vers `127.0.0.1:8090` pour la vérification Meta. |
| Enregistrement du Webhook dans Meta Developer App | **Action manuelle requise** | Meta doit pouvoir appeler `GET /webhook/whatsapp` via l'URL HTTPS publique temporaire. |

---

## 3. Actions Manuelles Requises pour Débloquer la Phase 6C

1. **Dans Meta for Developers (numéro de test Sandbox uniquement, sans toucher à votre numéro personnel `+212`) :**
   - Récupérer : `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_ACCESS_TOKEN` (temporaire Sandbox), `META_APP_SECRET` (Paramètres > Général) et choisir un `WHATSAPP_VERIFY_TOKEN` aléatoire.
   - Ajouter votre numéro de test autorisé dans la liste des destinataires Sandbox Meta.
2. **Dans votre fichier `.env` local (ne jamais coller vos tokens dans le chat) :**
   Renseigner :
   - `WHATSAPP_ACCESS_TOKEN=...`
   - `META_APP_SECRET=...`
   - `WHATSAPP_VERIFY_TOKEN=...`
   - `WHATSAPP_PHONE_NUMBER_ID=...`
   - `WHATSAPP_ALLOWED_NUMBERS=...` (format E.164 sans `+` ou avec `+`, ex. `1555...` ou le numéro de test autorisé)
3. **Tunnel HTTPS temporaire (`cloudflared`) :**
   - Installer `cloudflared` (ou autoriser son lancement via Docker `cloudflare/cloudflared`) pour exposer **uniquement** `http://127.0.0.1:8090`.
   - Renseigner l'URL `https://<tunnel>/webhook/whatsapp` et `WHATSAPP_VERIFY_TOKEN` dans Meta > WhatsApp > Configuration, puis s'abonner au champ `messages`.

---

## 4. Verdict Final

**Verdict : `FAIL`** *(bloqué par l'absence des identifiants Meta Sandbox dans `.env` et du tunnel HTTPS ; aucune donnée personnelle touchée, aucun résultat simulé).*

Dès que vous aurez renseigné ces variables dans `.env` local et autorisé l'ouverture du tunnel HTTPS temporaire vers `127.0.0.1:8090`, nous pourrons exécuter les 13 tests fonctionnels réels avec le numéro de test Meta Sandbox.
