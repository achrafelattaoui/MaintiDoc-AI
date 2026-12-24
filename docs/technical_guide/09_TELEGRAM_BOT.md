# 09 — Intégration Bot Telegram (`@MaintiDocAI_bot`)

## A. Objectif de cette partie
Permettre aux techniciens et encadrants autorisés d'interroger MaintiDoc AI directement depuis Telegram (`@MaintiDocAI_bot`), tout en conservant le pipeline RAG, les citations documentaires, l'inférence 100 % locale via Ollama et un contrôle d'accès strict par liste blanche numérique.

## B. Fonctionnement détaillé
1. **Mode Long Polling unique** : le conteneur `maintidoc-telegram-bot` interroge l'API Telegram sans exposer de port entrant sur le PC.
2. **Contrôle d'accès Default Deny** : `parse_allowed_user_ids@L9` charge `TELEGRAM_ALLOWED_USER_IDS` (entiers). `is_authorized@L19` vérifie chaque utilisateur.
3. **Commandes publiques vs protégées** :
   - `/id` et `/start` / `/help` : permettent même aux utilisateurs non autorisés de connaître leur identifiant numérique Telegram sans accéder au RAG.
   - `/status`, `/reset` et questions en texte libre : réservés aux IDs autorisés, avec limitation de débit par utilisateur (`UserRateLimiter@L28`).
4. **Relais vers FastAPI** : `MaintiDocApiClient` (`telegram_bot/api_client.py`) s'authentifie via `_ensure_auth@L55`, appelle `POST /api/ask` (`ask@L88`) ou `/health` (`check_health@L76`).
5. **Formatage & Découpage** : `telegram_bot/message_formatter.py` formate les citations (`format_citations@L10`), assemble la réponse (`format_rag_response@L36`) et découpe les messages longs (`split_message@L55`) pour respecter la limite Telegram (4096 caractères).

## C. Étapes d'exécution d'une question Telegram
1. L'utilisateur envoie un message à `@MaintiDocAI_bot`.
2. `MaintiDocBotHandlers.handle_text_message` appelle `_check_access@L66` (vérification liste blanche + `UserRateLimiter.allow@L36`).
3. Si autorisé, `MaintiDocApiClient.ask@L88` envoie la question à `http://api:8000/api/ask` (réseau Docker interne) avec authentification JWT.
4. FastAPI exécute LangGraph + RAG + Ollama local et retourne réponse + citations.
5. `format_rag_response@L36` et `split_message@L55` renvoient la réponse structurée dans le chat Telegram.

## D. Dossiers et fichiers impliqués
| Fichier | Rôle |
|---|---|
| `telegram_bot/main.py` | Point d'entrée, logging, construction `Application` Telegram et lancement polling |
| `telegram_bot/config.py` | Chargement et validation stricte des variables d'environnement (`BotConfig`) |
| `telegram_bot/access_control.py` | Liste blanche numérique et `UserRateLimiter` |
| `telegram_bot/handlers.py` | Gestion des commandes (`/start`, `/help`, `/id`, `/status`, `/reset`) et messages texte |
| `telegram_bot/api_client.py` | Client HTTP asynchrone vers FastAPI (`/api/login`, `/health`, `/api/ask`) |
| `telegram_bot/message_formatter.py` | Mise en forme Markdown/texte, citations et découpage multi-messages |
| `telegram_bot/Dockerfile` | Image dédiée du service Telegram |

## E. Classes et fonctions importantes
- `telegram_bot/main.py` : `configure_logging@L16`, `build_application@L27`, `main@L53`.
- `telegram_bot/config.py` : `BotConfigError@L11`, `BotConfig@L16` (`from_env@L29`).
- `telegram_bot/access_control.py` : `parse_allowed_user_ids@L9`, `is_authorized@L19`, `UserRateLimiter@L28` (`allow@L36`, `reset_user@L48`).
- `telegram_bot/handlers.py` : `MaintiDocBotHandlers@L45` (`_mask_user_id@L60`, `_check_access@L66`, `start_command@L77`, `help_command@L85`, `id_command@L93`, `status_command@L103`, `reset_command@L112`, `handle_text_message`).
- `telegram_bot/api_client.py` : `MaintiDocApiError@L11`, `RagQueryResult@L16`, `MaintiDocApiClient@L26` (`_ensure_auth@L55`, `check_health@L76`, `ask@L88`).
- `telegram_bot/message_formatter.py` : `format_citations@L10`, `format_rag_response@L36`, `split_message@L55`.

## F. Relations entre fichiers et communications
- `telegram_bot` s'exécute dans son propre conteneur Docker (`docker-compose.yml`, profil `app`).
- Il communique avec `api` via le réseau Docker (`http://api:8000`) et avec `api.telegram.org` en HTTPS sortant.
- Aucun secret ou ID utilisateur n'est loggé en clair (`_mask_user_id@L60`).

## G. Technologies utilisées
- **Python-Telegram-Bot** (mode Long Polling).
- **HTTP client asynchrone** (`httpx`) vers FastAPI.
- **Docker** (service isolé `telegram_bot`).

## H. Tests qui valident cette partie
- Tests unitaires dans `tests/` couvrant le contrôle d'accès, le client API et le formatage (`203 passed` dans la suite non-intégration).
- Tests réels validés depuis Telegram : `/start`, `/id`, `/status` et question RAG avec citations.

## I. Questions probables du professeur (Soutenance)
1. **Pourquoi avoir choisi le mode Long Polling plutôt qu'un Webhook pour Telegram ?**
   Le Long Polling ne nécessite ni IP publique ni tunnel HTTPS entrant pour Telegram, ce qui réduit la surface d'exposition sur un poste local/serveur interne.
2. **Comment garantissez-vous qu'un inconnu sur Telegram ne puisse pas interroger vos documents industriels ?**
   Par une liste blanche stricte d'identifiants numériques (`TELEGRAM_ALLOWED_USER_IDS`) appliquée en *Default Deny* dans `_check_access`.
3. **Pourquoi la commande `/id` est-elle accessible même aux utilisateurs non autorisés ?**
   Pour permettre à un nouvel utilisateur légitime (comme un encadrant) d'obtenir facilement son ID numérique à communiquer à l'administrateur, sans lui donner accès au RAG ni à `/status`.
4. **Le bot Telegram appelle-t-il directement PostgreSQL ou Ollama ?**
   Non, il passe exclusivement par l'API FastAPI (`POST /api/ask`), ce qui préserve la centralisation du RBAC, de l'audit et du pipeline LangGraph/RAG.
5. **Que se passe-t-il si une réponse RAG dépasse la limite de 4096 caractères de Telegram ?**
   `split_message` découpe proprement la réponse en plusieurs messages successifs.
6. **Comment protégez-vous les identifiants utilisateurs dans les logs ?**
   `_mask_user_id` masque partiellement l'ID numérique dans les journaux applicatifs.
7. **Que fait `UserRateLimiter` ?**
   Il limite la fréquence des requêtes par utilisateur autorisé afin d'éviter la saturation d'Ollama CPU/GPU.
8. **Pourquoi faut-il une seule instance du bot en Long Polling ?**
   Telegram rejette les appels `getUpdates` concurrents avec le même token (`Conflict`), ce qui est évité en gérant une instance unique via Docker Compose.
9. **Comment le bot gère-t-il l'expiration de son jeton auprès de FastAPI ?**
   `MaintiDocApiClient._ensure_auth` ré-authentifie automatiquement le client si nécessaire avant ou lors d'un appel.
10. **Le token du bot est-il stocké dans le code ou Git ?**
    Non, uniquement dans le fichier `.env` local exclu par `.gitignore` et injecté par Docker Compose.
