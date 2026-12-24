# 13 — Infrastructure Docker, Réseaux, Volumes et Déploiement Local

## A. Objectif de cette partie
Conteneuriser de manière reproductible, sécurisée et isolée les services MaintiDoc AI (PostgreSQL/pgvector, API FastAPI, Bot Telegram, Service WhatsApp) tout en communiquant avec Ollama sur l'hôte Windows et en protégeant les autres projets présents sur la machine (notamment FraudLens sur le port `5432`).

## B. Fonctionnement détaillé
1. **Services orchestrés** (`docker-compose.yml`) :
   - `postgres` (`pgvector/pgvector:pg16`) : toujours actif par défaut ou requis par les profils, exposé uniquement sur `127.0.0.1:5433:5432`, volume `maintidoc_pgvector_data`.
   - `api` (profil `app`, build `Dockerfile`) : utilisateur non-root `maintidoc` (UID/GID `10001`), exposé sur `127.0.0.1:8014:8000` (ou port configuré), montages cache Hugging Face en lecture seule (`HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`), `OLLAMA_BASE_URL=http://host.docker.internal:11434`.
   - `telegram_bot` (profil `app`, build `telegram_bot/Dockerfile`) : Long Polling vers Telegram, appelle `http://api:8000`.
   - `whatsapp_bot` (`whatsapp_bot/Dockerfile`) : exposé uniquement sur `127.0.0.1:8090:8090`, volume persistant `whatsapp_queue_data` pour sa file SQLite WAL.
2. **Optimisation & Sécurité Docker** :
   - Exécution non-root (`UID/GID 10001`).
   - Liaison exclusive sur `127.0.0.1` (aucune exposition réseau publique accidentelle).
   - Réutilisation du cache Hugging Face de l'hôte monté en lecture seule (`:ro`) pour éviter de dupliquer plusieurs Go de modèles BGE-M3 / CLIP / Whisper.
   - Image optimisée (`2.56 Go` lors de la Phase 13.5, contre `10.9 Go` initialement en Phase 12.2).

## C. Étapes d'exécution (Démarrage complet)
1. Vérifier qu'Ollama tourne sur l'hôte Windows (`11434`).
2. Démarrer la base : `docker compose up -d postgres`.
3. Démarrer la stack applicative : `docker compose --profile app up -d`.
4. Vérifier les healthchecks : `docker compose ps` (`/health` et `/ready` sur FastAPI, `pg_isready` sur PostgreSQL).

## D. Dossiers et fichiers impliqués
| Fichier | Rôle |
|---|---|
| `docker-compose.yml` | Définition des 4 services (`postgres`, `api`, `telegram_bot`, `whatsapp_bot`), profils, volumes, ports |
| `Dockerfile` | Image multi-étapes/optimisée de `maintidoc-api` (non-root `10001`) |
| `telegram_bot/Dockerfile` | Image légère dédiée au bot Telegram |
| `whatsapp_bot/Dockerfile` | Image légère dédiée au service webhook WhatsApp |
| `.env.example` | Modèle de variables d'environnement documentées (sans secrets) |
| `.gitignore` | Exclusion stricte de `.env`, caches, outputs GGUF, bases temporaires |

## E. Classes et fonctions importantes
*(Infrastructure déclarative YAML/Dockerfile — aucune classe Python ; voir les points d'entrée lancés : `uvicorn app.main:app`, `python -m telegram_bot.main`, `uvicorn whatsapp_bot.main:app`).*

## F. Relations entre fichiers et communications
- `api`, `telegram_bot` et `whatsapp_bot` résolvent `postgres` et `api` par DNS interne Docker.
- `api` atteint Ollama sur l'hôte via `host.docker.internal:11434`.
- Le stockage durable est isolé dans les volumes Docker `maintidoc_pgvector_data`, `maintidoc_hf_cache` et `whatsapp_queue_data`.

## G. Technologies utilisées
- **Docker Desktop & Docker Compose v2**.
- **WSL2** (backend Linux sous Windows).
- **pgvector/pgvector:pg16**.
- **Variables offline Hugging Face** (`HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`).

## H. Tests qui valident cette partie
- Validation `docker compose config --quiet`.
- Exécution réelle validée dans Docker : `maintidoc-api`, `postgres`, `telegram_bot` et `whatsapp_bot` (healthchecks HTTP 200).

## I. Questions probables du professeur (Soutenance)
1. **Comment le conteneur `maintidoc-api` accède-t-il à Ollama qui tourne sur Windows ?**
   Via l'hôte spécial Docker Desktop `http://host.docker.internal:11434` configuré dans `docker-compose.yml` pour le service `api`, sans modifier la config locale `127.0.0.1` utilisée hors Docker.
2. **Pourquoi bind tous les ports sur `127.0.0.1` (ex. `127.0.0.1:8014:8000`, `127.0.0.1:8090:8090`) ?**
   Pour n'exposer aucun service sur le réseau local ou Internet ; seul un tunnel HTTPS ciblé (pour le webhook WhatsApp) peut relayer `127.0.0.1:8090` si nécessaire.
3. **Pourquoi l'API s'exécute-t-elle sous l'UID `10001` (`maintidoc`) ?**
   Par principe de moindre privilège : éviter qu'une compromission applicative ne donne un accès `root` dans le conteneur.
4. **Comment évitez-vous que le conteneur API ne retélécharge BGE-M3 et CLIP à chaque recréation ?**
   Le cache Hugging Face de l'hôte est monté en lecture seule (`:ro`) avec `HF_HUB_OFFLINE=1` et `TRANSFORMERS_OFFLINE=1`.
5. **Comment cohabitent MaintiDoc AI et d'autres projets Docker sur la même machine ?**
   MaintiDoc utilise des noms de conteneurs, volumes (`maintidoc_pgvector_data`, `whatsapp_queue_data`) et ports dédiés (`5433`, `8014`, `8090`).
6. **Que permet le profil `--profile app` dans `docker-compose.yml` ?**
   De pouvoir démarrer PostgreSQL seul lors du développement local (Uvicorn sur l'hôte) ou toute la stack conteneurisée avec `--profile app`.
7. **Pourquoi `whatsapp_bot` a-t-il son propre volume `whatsapp_queue_data` ?**
   Pour conserver sa file d'attente SQLite WAL en cas de redémarrage du conteneur, sans perdre de messages entrants ni provoquer de doublons.
8. **Comment l'image Docker a-t-elle été réduite de 10,9 Go à 2,56 Go ?**
   En supprimant les dépendances inutiles/CUDA lourdes dans l'image CPU et en externalisant les caches modèles hors de la couche image.
9. **Que se passe-t-il si le conteneur `postgres` n'est pas encore prêt quand `api` démarre ?**
   `depends_on` avec `condition: service_healthy` attend que `pg_isready` réussisse avant de démarrer l'API.
10. **Où sont stockées les clés secrètes et tokens ?**
    Exclusivement dans `.env` sur l'hôte (non versionné par `.gitignore`), injectés au runtime par Docker Compose.
