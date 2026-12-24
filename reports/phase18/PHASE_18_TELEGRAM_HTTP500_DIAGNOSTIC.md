# Phase 18 — Diagnostic HTTP 500 lors d'une question Telegram

**Date :** 2026-12-24  
**Verdict :** `ROOT CAUSE IDENTIFIED`

---

## 1. Cause exacte de l'erreur

Lorsqu'une question technique (ex. `Quel est le sens de AL-01 ?`) est envoyée depuis `@MaintiDocAI_bot` vers `http://api:8000/api/ask`, le conteneur `maintidoc-api` lève une exception **`RuntimeError` (HTTP 500)** car il tente de contacter Ollama sur **`http://127.0.0.1:11434`** à l'intérieur du conteneur au lieu de l'hôte Windows (`host.docker.internal:11434`).

En effet :
- `docker-compose.yml` (ligne 48) prévoit `OLLAMA_BASE_URL: ${OLLAMA_BASE_URL:-http://host.docker.internal:11434}` et `extra_hosts: ["host.docker.internal:host-gateway"]` (lignes 36-37).
- Toutefois, le fichier `.env` local contient **`OLLAMA_BASE_URL=http://127.0.0.1:11434`**, ce qui écrase la valeur Docker par défaut dans `maintidoc-api` (`OLLAMA_BASE_URL=http://127.0.0.1:11434` vérifié dans le conteneur).
- Dans le réseau du conteneur `maintidoc-api`, `127.0.0.1:11434` pointe vers le conteneur lui-même (où aucun serveur Ollama n'écoute), provoquant `[Errno 111] Connection refused`.

---

## 2. Traceback pertinente (`maintidoc-api`, sans secrets)

```text
Traceback (most recent call last):
  File "/app/app/agent/llm.py", line 102, in _inspect_model
    resp = client.post(url, json={"name": self._model_name})
...
httpx.ConnectError: [Errno 111] Connection refused

The above exception was the direct cause of the following exception:

Traceback (most recent call last):
...
  File "/app/app/main.py", line 770, in ask
    agent = get_agent(use_mock=req.use_mock)
            ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/app/app/main.py", line 267, in get_agent
    llm = OllamaClient(
          ^^^^^^^^^^^^^
  File "/app/app/agent/llm.py", line 83, in __init__
    self._inspect_model()
  File "/app/app/agent/llm.py", line 133, in _inspect_model
    raise RuntimeError(
RuntimeError: Cannot connect to Ollama server at http://127.0.0.1:11434: [Errno 111] Connection refused. Ensure Ollama is running ('ollama serve'). Silent fallback to mock is strictly forbidden outside tests.
```

---

## 3. Requête Telegram -> API réellement envoyée

Dans [api_client.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/telegram_bot/api_client.py#L95-L115) :
- **Méthode et URL :** `POST http://api:8000/api/ask`
- **Headers :** `Content-Type: application/json` (aucun header `Authorization` ni `X-CSRF-Token` en `DEMO_MODE=true`)
- **Payload JSON :**
  ```json
  {
    "question": "Quel est le sens de AL-01 ?",
    "user_id": "tg_<TELEGRAM_USER_ID>",
    "use_mock": false,
    "use_precomputed": false
  }
  ```
- **Réponse reçue par le bot :** HTTP 500 -> affichée comme `Erreur : Erreur du backend MaintiDoc (HTTP 500).`

---

## 4. Comparaison avec une requête API fonctionnelle

| Aspect | Requête Web / Uvicorn hôte (`127.0.0.1:8014`) | Requête Telegram -> `maintidoc-api` (Docker) |
|---|---|---|
| **Endpoint** | `POST /api/ask` | `POST http://api:8000/api/ask` |
| **Auth / RBAC (`ask()`)** | Passe (`DEMO_MODE=true`) | Passe (`DEMO_MODE=true`) |
| **Payload `AskRequest`** | `question`, `use_mock=false`, `use_precomputed=false` | `question`, `user_id="tg_..."`, `use_mock=false`, `use_precomputed=false` |
| **`OLLAMA_BASE_URL` effectif** | `http://127.0.0.1:11434` (hôte Windows, Ollama actif) | `http://127.0.0.1:11434` (loopback du conteneur, **pas d'Ollama**) |
| **Résultat** | HTTP 200 | **HTTP 500 (`Connection refused`)** |

### Composants écartés
- **JWT / CSRF / RBAC :** non en cause (l'endpoint `ask()` dépasse les contrôles d'accès et de quota jusqu'à la ligne 770).
- **Format JSON / champs obligatoires :** conformes à `AskRequest`.
- **PostgreSQL / BGE-M3 / CLIP / LangGraph :** non atteints car l'échec survient dès l'initialisation de `OllamaClient` à la ligne 267 de `app/main.py`.

---

## 5. Fichiers et lignes concernés

- [app/main.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/main.py#L267) : `get_agent()` instancie `OllamaClient(base_url=settings.OLLAMA_BASE_URL, ...)`.
- [app/main.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/main.py#L770) : `ask()` appelle `get_agent(use_mock=req.use_mock)`.
- `app/agent/llm.py` (dans le conteneur, lignes `83`, `102`, `133`) : `OllamaClient.__init__()` -> `_inspect_model()` lève `RuntimeError` sur `httpx.ConnectError`.
- [docker-compose.yml](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/docker-compose.yml#L48) : `OLLAMA_BASE_URL: ${OLLAMA_BASE_URL:-http://host.docker.internal:11434}` écrasé par `.env` (`OLLAMA_BASE_URL=http://127.0.0.1:11434`).

---

## 6. Correction recommandée (non appliquée à ce stade)

1. Fournir `OLLAMA_BASE_URL=http://host.docker.internal:11434` au conteneur `maintidoc-api` (soit en surchargeant `OLLAMA_BASE_URL` lors du `docker compose up`, soit dans `docker-compose.yml` pour le service `api` si l'hôte doit garder `127.0.0.1` dans `.env` pour Uvicorn local).
2. Vérifier depuis `maintidoc-api` que `http://host.docker.internal:11434/api/tags` répond (et si Ollama sur Windows n'écoute que sur `127.0.0.1:11434`, vérifier l'accessibilité via `host.docker.internal`).
3. Recréer uniquement `maintidoc-api` (`docker compose --profile app up -d --no-deps --force-recreate api`).

---

## 7. Tests nécessaires après correction

1. `curl` depuis l'intérieur de `maintidoc-api` vers `http://host.docker.internal:11434/api/tags` -> HTTP 200.
2. `POST http://127.0.0.1:8015/api/ask` avec `{"question": "Quel est le sens de AL-01 ?", "user_id": "tg_test", "use_mock": false, "use_precomputed": false}` -> HTTP 200 avec réponse et citations.
3. Test réel dans `@MaintiDocAI_bot` sur Telegram : envoyer `Quel est le sens de AL-01 ?` et vérifier la réception de la réponse RAG + citations.
