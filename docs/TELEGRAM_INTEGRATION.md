# Intégration Telegram (`app/integrations/telegram_bot.py`)

## Fonctionnement
Le endpoint `POST /api/telegram/webhook` reçoit les mises à jour JSON Telegram (`TelegramUpdate`) et les transmet à `MaintiDocAgent` :
- **Entrées supportées :** Questions textuelles, légendes avec photo, commandes `/start` et `/help`.
- **Sortie :** Réponse formatée (`format_telegram_reply()`) préservant le statut (`answered`, `abstained`, `needs_clarification`, `refused`, `needs_human_approval`) et jusqu'à 5 citations (`document_id`, `page`, `element_id`).

## Sécurité
- `TELEGRAM_BOT_TOKEN` et `TELEGRAM_WEBHOOK_SECRET` injectés uniquement via variables d'environnement.
- Vérification obligatoire du header `X-Telegram-Bot-Api-Secret-Token` (`verify_telegram_webhook_secret`).
- Contrôle d'accès par liste blanche `TELEGRAM_ALLOWED_USER_IDS` (`HTTP 403` sinon).
- Rate limiting par utilisateur (`20` requêtes/minute) et suppression des préfixes de commandes (`/cmd`) sans exécution shell.
- Aucune approbation de ticket possible directement depuis Telegram (`needs_human_approval` renvoie vers l'interface web authentifiée).
