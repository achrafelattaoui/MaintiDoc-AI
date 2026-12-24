# MaintiDoc AI — Service WhatsApp Cloud API (`whatsapp_bot`)

Service Docker indépendant (utilisateur non-root `maintidoc` UID/GID `10001`) exposant uniquement le webhook Meta WhatsApp Cloud API sur le port interne `8090` (lié sur `127.0.0.1:8090` sur l'hôte).

## Sécurité
- Vérification `GET /webhook/whatsapp` (`hub.mode=subscribe` + `hub.verify_token`).
- Validation HMAC-SHA256 `X-Hub-Signature-256` sur les octets bruts (`META_APP_SECRET`).
- Liste blanche stricte **Default Deny** (`WHATSAPP_ALLOWED_NUMBERS`).
- Déduplication par `message.id` et limitation de débit par expéditeur.
- Authentification serveur vers FastAPI (`POST /api/login` + CSRF -> `POST /api/ask`).
- Aucun secret ni numéro complet dans les logs.

## Démarrage (hors numéro personnel, mode test/sandbox Meta)
1. Renseigner dans `.env` local (jamais commité) :
   `WHATSAPP_ACCESS_TOKEN`, `META_APP_SECRET`, `WHATSAPP_VERIFY_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_ALLOWED_NUMBERS`.
2. Lancer le service :
   ```powershell
   docker compose --profile whatsapp up -d --build
   ```
3. Pour des tests Meta réels temporaires, exposer uniquement `http://127.0.0.1:8090` via Cloudflare Tunnel (`cloudflared tunnel --url http://127.0.0.1:8090`), sans jamais exposer PostgreSQL (`5433`) ni Ollama (`11434`).
