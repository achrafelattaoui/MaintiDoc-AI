# 00 — Vue d'Ensemble du Projet MaintiDoc AI

### A. Présentation
- **Objectif :** MaintiDoc AI est un assistant documentaire multimodal et agentique dédié à la maintenance industrielle (baie SAN `SAN-LAB-2000`, manuel de référence `SAN-MAN-001` v1.1). Il répond aux questions techniques avec citations vérifiées, bloque les opérations dangereuses, prend en charge la dictée vocale et expose un canal Web, Telegram (et WhatsApp préparé).
- **Rôle dans MaintiDoc AI :** Point d'entrée pédagogique de la cartographie technique (`docs/technical_guide/00` à `19` + `DOCUMENTATION_VALIDATION.md`).
- **Technologies utilisées :** Python 3.11, FastAPI, Uvicorn, Pydantic v2, PostgreSQL 16 + pgvector, LangGraph, Ollama (`qwen2.5:3b` par défaut en production), BGE-M3 (`1024` dim), CLIP ViT-B/32 (`512` dim), BGE-Reranker-v2-m3 (optionnel), Faster-Whisper Small INT8 CPU, serveur MCP JSON-RPC 2.0, Docker Compose.

### B. Arborescence
- `app/` : Backend FastAPI, Agent LangGraph, RAG, Audio ASR, Frontend HTML/CSS/JS.
- `telegram_bot/` : Service Docker Telegram Long Polling.
- `whatsapp_bot/` : Service Docker WhatsApp Cloud API (préparé, hors tests réels Meta).
- `mcp_server/` : Serveur MCP JSON-RPC stdio (tickets et historique).
- `db/migrations/` : Migrations SQL `001` à `008` + `rollbacks/`.
- `scripts/`, `eval/`, `training/`, `prompts/`, `data/`, `tests/`, `docs/`.

### C. Tableau des fichiers essentiels pour démarrer
| Fichier | Fonction principale | Classes/fonctions importantes | Importance |
|---|---|---|---|
| `app/main.py` | Point d'entrée FastAPI et routes API | `lifespan`, `ask`, `login`, `logout`, `me`, `approve_ticket` | Critique |
| `app/agent/graph.py` | Graphe d'orchestration LangGraph | `build_maintidoc_graph`, `MaintiDocAgent` | Critique |
| `app/rag/search.py` | Recherche hybride dense + lexicale + CLIP + RRF | `HybridRrfSearcher`, `compute_rrf_weighted` | Critique |
| `app/rag/store.py` | Stockage PostgreSQL / pgvector & migrations | `PgVectorStore` | Critique |
| `app/core/auth.py` | JWT HS256, PBKDF2, CSRF, RBAC | `authenticate_user`, `get_current_user` | Critique |
| `docker-compose.yml` | Orchestration des services Docker | `postgres`, `api`, `telegram_bot`, `whatsapp_bot` | Critique |

### D. Explication du fonctionnement
1. L'utilisateur s'authentifie sur l'interface Web (`POST /api/login`) ou passe par `telegram_bot`.
2. Sa question arrive sur `POST /api/ask` ([app/main.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/main.py)).
3. FastAPI vérifie le JWT, le jeton CSRF, les groupes RBAC côté serveur et le quota.
4. `MaintiDocAgent` ([app/agent/graph.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/agent/graph.py)) exécute les nœuds LangGraph : `check_access -> risk_gate -> analyze_request -> retrieve -> consult_history -> build_answer -> verify_evidence -> decide` (ou `human_approval`).
5. Le RAG hybride (`HybridRrfSearcher` + `PgVectorStore`) interroge PostgreSQL/pgvector, Ollama (`qwen2.5:3b`) génère la réponse localement, et `verify_evidence` valide chaque citation (seuil `0,25`).

### E. Relations entre fichiers
- `app/main.py` importe `app/core/*`, `app/agent/graph.py`, `app/rag/*`, `app/audio/asr.py`, `mcp_server/security.py`.
- `telegram_bot/api_client.py` et `whatsapp_bot/api_client.py` appellent exclusivement `app/main.py` via HTTP (`/api/login`, `/api/ask`, `/health`).

### F. Flux de données
Question texte/image/audio → Authentification & RBAC → Embeddings BGE-M3 / CLIP + FTS → Fusion RRF → Contexte ordonné → Ollama `qwen2.5:3b` → Vérification citations → Réponse JSON `AgentOutput` → UI / Telegram.

### G. Comment retrouver une fonction
- Voir [17_FILE_INDEX.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/docs/technical_guide/17_FILE_INDEX.md) et [18_FUNCTION_INDEX.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/docs/technical_guide/18_FUNCTION_INDEX.md).

### H. Comment tester cette partie
```powershell
.venv\Scripts\python.exe -m pytest -m "not integration" -q --tb=short
```
Prérequis : `.venv` Python 3.11.

### I. Questions possibles du professeur
1. **Quel est l'objectif de MaintiDoc AI ?** Assistant multimodal et agentique de maintenance industrielle (SAN) garantissant des réponses traçables par citations vérifiées et une inférence 100 % locale via Ollama.
2. **Pourquoi ne pas utiliser OpenAI ou Gemini en production ?** Contrainte de souveraineté/confidentialité industrielle : 100 % local via Ollama (`qwen2.5:3b`), BGE-M3, CLIP et Faster-Whisper.
3. **Quel modèle LLM est utilisé en production ?** `qwen2.5:3b` (modèle de base). `qwen2.5:3b-maintidoc-ft` reste expérimental car `qwen2.5:3b` a obtenu de meilleurs résultats sur `Test20`.
4. **Comment évitez-vous les hallucinations ?** Filtrage RBAC SQL, prompt strict, vérification déterministe des citations (`LexicalOverlapEvaluator`, seuil `0,25`), et abstention automatique si preuve insuffisante.
5. **Comment est gérée la sécurité des actions sensibles ?** `risk_gate` bloque les actions hors périmètre (ex. failover) ; `create_ticket` exige `interrupt()` humain + jeton HMAC-SHA256 TTL 300s + idempotence `consumed_tokens`.
6. **Où sont stockés les vecteurs ?** Dans PostgreSQL 16 + extension `pgvector` (`text_chunks` 1024-d, `image_items` 512-d).
7. **Comment fonctionnent les canaux externes ?** `telegram_bot/` (Long Polling) et `whatsapp_bot/` (Webhook HTTPS) sont des conteneurs Docker séparés qui consomment l'API FastAPI sans dupliquer le RAG.
8. **Comment les utilisateurs sont-ils authentifiés ?** JWT HS256 en cookie `HttpOnly`, PBKDF2-HMAC-SHA256, double-submit CSRF et tables PostgreSQL `users`/`sessions`.
9. **Où se trouve le point d'entrée de l'API ?** `app/main.py` (`app = FastAPI(...)`).
10. **Comment vérifier que la stack est saine ?** `GET /health` (liveness) et `GET /ready` (connectivité PostgreSQL).
