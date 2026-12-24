# 01 — Architecture Générale

### A. Présentation
- **Objectif :** Décrire l'architecture modulaire et multi-conteneurs de MaintiDoc AI, les responsabilités de chaque couche et leurs interactions réseau.
- **Rôle dans MaintiDoc AI :** Séparer strictement présentation, API sécurisée, orchestration agentique, recherche hybride, stockage vectoriel/relationnel et canaux de messagerie.
- **Technologies utilisées :** Docker Compose, FastAPI, LangGraph, PostgreSQL 16 + pgvector, Ollama (hôte Windows via `host.docker.internal:11434`), JSON-RPC stdio (MCP).

### B. Arborescence
- `app/main.py`, `app/core/`, `app/agent/`, `app/rag/`, `app/audio/`, `app/integrations/`
- `mcp_server/`, `telegram_bot/`, `whatsapp_bot/`
- `docker-compose.yml`, `Dockerfile`

### C. Tableau des fichiers
| Fichier | Fonction principale | Classes/fonctions importantes | Importance |
|---|---|---|---|
| `docker-compose.yml` | Définition des services, réseaux et volumes | `postgres`, `api`, `telegram_bot`, `whatsapp_bot` | Critique |
| `Dockerfile` | Image runtime non-root de l'API (`UID 10001`) | Multi-stage `builder` / `runtime` | Critique |
| `app/core/config.py` | Configuration centralisée Pydantic v2 | `Settings`, `get_settings` | Critique |
| `app/main.py` | Point d'entrée HTTP et cycle de vie | `lifespan`, `get_agent` | Critique |

### D. Explication du fonctionnement
1. `postgres` démarre avec le volume persistant `maintidoc_pgvector_data`.
2. `api` attend `postgres` (`service_healthy`), valide la configuration sécurité (`validate_security_config()`) et applique la rétention d'audit.
3. `telegram_bot` attend `api` (`service_healthy`) et interroge `http://api:8000` sur le réseau Docker interne `projet_maintidoc_default`.
4. `api` communique avec Ollama sur l'hôte via `http://host.docker.internal:11434` (`extra_hosts: host-gateway`) et lit BGE-M3 / CLIP depuis le cache monté en lecture seule (`HF_HUB_OFFLINE=1`).

### E. Relations entre fichiers
`docker-compose.yml` -> lance `app/main.py` (`api`), `telegram_bot/main.py` (`telegram_bot`), `whatsapp_bot/main.py` (`whatsapp_bot`), et `postgres`.

### F. Flux de données
Client (Web / Telegram) → `api:8000` → `PgVectorStore` (`postgres:5432`) + `OllamaClient` (`host.docker.internal:11434`) → Réponse JSON `AgentOutput`.

### G. Comment retrouver une fonction
- Configuration globale : `Settings` dans [app/core/config.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/core/config.py#L28).
- Construction de l'agent singleton : `get_agent` dans [app/main.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/main.py).

### H. Comment tester cette partie
```powershell
docker compose --profile app config --quiet
curl.exe -fsS http://127.0.0.1:8015/ready
```

### I. Questions possibles du professeur
1. **Pourquoi séparer `telegram_bot` et `api` en deux conteneurs ?** Isolation des pannes, moindre privilège (`telegram_bot` n'a ni accès DB ni modèles IA), et réutilisation d'un seul moteur RAG.
2. **Comment `api` dans Docker parle-t-il à Ollama sur Windows ?** Via `OLLAMA_BASE_URL=http://host.docker.internal:11434` et `extra_hosts: ["host.docker.internal:host-gateway"]`.
3. **Pourquoi monter le cache Hugging Face en `:ro` avec `HF_HUB_OFFLINE=1` ?** Évite le retéléchargement de ~2,9 Go de modèles à chaque recréation de conteneur et garantit un fonctionnement hors ligne.
4. **Quel réseau relie les conteneurs ?** Le réseau bridge Compose `projet_maintidoc_default`.
5. **Quels ports sont exposés sur l'hôte ?** Uniquement sur `127.0.0.1` (`8015` pour API, `5433` pour PostgreSQL, `8090` optionnel pour WhatsApp).
6. **Que fait `lifespan()` au démarrage de FastAPI ?** Valide les secrets/invariants de sécurité (`validate_security_config`) et applique la rétention des logs d'audit (`enforce_audit_retention`).
7. **Comment éviter les conflits avec un autre projet Docker sur la même machine ?** Utilisation de ports hôtes dédiés (`5433` au lieu de `5432`, `8015` au lieu de `8000`).
8. **Les conteneurs tournent-ils en root ?** Non, tous utilisent l'utilisateur `maintidoc` (`UID/GID 10001`).
9. **Que se passe-t-il si `ENVIRONMENT=production` sans `AUTH_SECRET_KEY` ?** `validate_security_config()` lève `ValueError` et refuse de démarrer.
10. **Où sont persistées les données ?** Dans `maintidoc_pgvector_data` (PostgreSQL), `maintidoc_logs` et `whatsapp_queue_data`.
