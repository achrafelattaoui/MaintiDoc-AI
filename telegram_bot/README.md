# MaintiDoc AI — Bot Telegram (Long Polling)

Interface Telegram légère et sécurisée connectée exclusivement à l'API FastAPI de MaintiDoc AI (aucun RAG parallèle, aucune API LLM cloud).

## 1. Création du bot avec `@BotFather`

1. Ouvrez Telegram et recherchez **`@BotFather`** (compte officiel vérifié).
2. Envoyez `/newbot`.
3. Nom du bot : `MaintiDoc AI`.
4. Username : `MaintiDocAI_bot` (ou proche si indisponible).
5. Copiez le jeton fourni et placez-le **uniquement** dans `.env` (`TELEGRAM_BOT_TOKEN=...`).

## 2. Récupérer les identifiants numériques Telegram (`TELEGRAM_ALLOWED_USER_IDS`)

1. Sur Telegram, envoyez `/start` à `@userinfobot` (ou `@getmyid_bot`).
2. Notez votre identifiant numérique (ex. `123456789`).
3. Demandez à votre professeur son identifiant numérique.
4. Ajoutez les identifiants séparés par des virgules dans `.env` :
   `TELEGRAM_ALLOWED_USER_IDS=123456789,987654321`

## 3. Démarrage avec Docker Compose

```bash
docker compose --profile app up -d postgres api telegram_bot
# Ou uniquement le bot (si postgres + api tournent déjà) :
docker compose --profile telegram up -d telegram_bot
```

## 4. Commandes disponibles

- `/start` : présentation de MaintiDoc AI (accès refusé si non autorisé).
- `/help` : aide d'utilisation.
- `/status` : disponibilité du backend FastAPI.
- `/reset` : réinitialisation de la session utilisateur.
- Message texte : transmis à `POST /api/ask` avec restitution des citations.
