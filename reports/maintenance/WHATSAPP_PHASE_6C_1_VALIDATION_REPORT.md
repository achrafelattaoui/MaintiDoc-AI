# MaintiDoc AI — Phase 6C.1 : Validation Meta Sandbox et Préparation du Tunnel HTTPS

**Date :** 2026-12-24  
**Verdict :** `BLOCKED` *(Service `whatsapp_bot`, contrôles de sécurité, 9/9 tests unitaires et image `cloudflare/cloudflared:latest` validés ; bloqué uniquement par l'absence des 5 variables Meta Sandbox dans `.env`)*

---

## 1. Présence des Cinq Variables Meta dans `.env`

| Variable | État |
|---|---|
| `WHATSAPP_ACCESS_TOKEN` | `ABSENT` |
| `META_APP_SECRET` | `ABSENT` |
| `WHATSAPP_VERIFY_TOKEN` | `ABSENT` |
| `WHATSAPP_PHONE_NUMBER_ID` | `ABSENT` |
| `WHATSAPP_ALLOWED_NUMBERS` | `ABSENT` |

*(Aucune valeur affichée, inventée ou modifiée.)*

---

## 2. État des Tests Unitaires et du Service `whatsapp_bot`

- **Tests unitaires (`pytest tests/whatsapp/test_whatsapp_bot.py -q`) :** **`9/9` réussis** (`0` échec, exécutés sans modification).
- **Configuration Docker ([docker-compose.yml](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/docker-compose.yml#L125-L163)) :**
  - Conteneur `maintidoc-whatsapp-bot` non-root (`UID/GID 10001`).
  - Port exposé uniquement en local : **`127.0.0.1:${WHATSAPP_PORT:-8090}:8090`**.
  - Healthcheck : `http://127.0.0.1:8090/health`.
- **Sécurité & Webhook vérifiés ([main.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/whatsapp_bot/main.py), [security.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/whatsapp_bot/security.py)) :**
  - `GET /webhook/whatsapp` : vérification `hub.mode=subscribe` + `hub.verify_token` en temps constant (`hmac.compare_digest`).
  - `POST /webhook/whatsapp` : validation HMAC-SHA256 `X-Hub-Signature-256` sur octets bruts (`403` si invalide/absente).
  - Déduplication par `message.id` (`MessageDeduplicator`), rate limiting par expéditeur (`UserRateLimiter`), liste blanche **Default Deny** (`WHATSAPP_ALLOWED_NUMBERS`), masquage PII (`mask_phone` -> `***XXX`), aucun secret dans les logs.
- **Chaîne d'exécution préservée :**
  `WhatsApp Meta Sandbox → Webhook (/webhook/whatsapp) → whatsapp_bot → FastAPI (http://api:8000) → LangGraph/RAG → Ollama local (qwen2.5:3b) → réponse WhatsApp`.  
  *(Telegram, PostgreSQL, FastAPI et Ollama restent inchangés ; aucune API LLM cloud.)*

---

## 3. Image Cloudflare et Commande de Tunnel Préparée (Non Démarrée)

- **Image locale vérifiée :** `cloudflare/cloudflared:latest`
  - **ID :** `sha256:1984c699f48667554b8249e4f4953bf3d217ec20a9f6974a3770fb79712087e4`
  - **Base :** `gcr.io/distroless/base-debian13:nonroot-amd64`
  - **Date de build CI :** `2026-12-17 17:31:51 UTC` (commit `73fc76dfd2`)
- **Surface d'exposition :** cible **exclusivement** `127.0.0.1:8090` (aucun accès à PostgreSQL `5433`, Ollama `11434`, FastAPI `8015` ou Docker API).
- **Commande temporaire préparée (à exécuter uniquement après autorisation) :**
  ```powershell
  docker run -d --rm --name maintidoc-wa-tunnel `
    --add-host=host.docker.internal:host-gateway `
    cloudflare/cloudflared:latest `
    tunnel --no-autoupdate --url http://host.docker.internal:8090
  ```
- **Arrêt propre prévu :**
  ```powershell
  docker stop maintidoc-wa-tunnel
  ```

---

## 4. Étapes Manuelles Meta Developer Dashboard Restantes

1. Renseigner les 5 variables Meta Sandbox dans `.env` local (sans utiliser votre numéro personnel `+212`).
2. Démarrer `maintidoc-whatsapp-bot` et le tunnel temporaire `maintidoc-wa-tunnel` (après votre autorisation).
3. Dans **Meta Developer Dashboard > WhatsApp > Configuration** :
   - **Callback URL :** `https://<URL_DU_TUNNEL>/webhook/whatsapp`
   - **Verify Token :** valeur de `WHATSAPP_VERIFY_TOKEN` dans `.env`
   - **Webhook field :** s'abonner à **`messages`**.

---

## 5. Verdict Final

**Verdict : `BLOCKED`**

- **Prêt :** `whatsapp_bot/`, `9/9` tests unitaires, sécurité HMAC/RBAC/allowlist et image `cloudflare/cloudflared:latest`.
- **Bloquant :** les 5 variables Meta Sandbox sont encore `ABSENT` dans `.env`.

En attente de la mise à jour de votre `.env` local et de votre autorisation explicite pour démarrer le tunnel temporaire.
