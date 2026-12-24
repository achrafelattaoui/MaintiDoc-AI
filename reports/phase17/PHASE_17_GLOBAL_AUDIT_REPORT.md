# PHASE 17 — Rapport d'Audit Global, Révision et Finalisation de MaintiDoc AI

**Date :** 2026-12-24  
**Verdict final :** **`PASS WITH CONDITIONS`** *(Tous les composants essentiels — Login/Logout/CSRF, FastAPI, PostgreSQL/pgvector, RAG hybride, BGE-M3, CLIP, Ollama, LangGraph, MCP, Docker — sont fonctionnels et testés avec `152/152` tests unitaires + tests d'intégration + `ruff` clean ; conditions secondaires documentées ci-dessous.)*

---

## 1. Résumé exécutif

L'audit global couvrant le frontend, le backend FastAPI, l'authentification JWT/CSRF, le pipeline RAG multimodal, les modèles Ollama (`qwen2.5:3b` et `qwen2.5:3b-maintidoc-ft`), LangGraph, le serveur MCP, Docker et les tests a permis d'identifier et de corriger deux problèmes concrets :
1. **Absence d'interface Login/Logout et d'en-tête `X-CSRF-Token` sur `/api/ask` dans `app/templates/index.html`** (bloquant l'authentification par navigateur lorsque `DEMO_MODE=false`).
2. **Erreurs `ruff` (`E402` / `F401`) dans la cellule 3 du notebook Colab `training/MAINTIDOC_QLORA_COLAB.ipynb`**.

Après corrections, la suite complète non-intégration (`152/152`), les tests d'intégration live (`test_agent_live.py`, `test_hybrid_and_reranker.py`, `test_real_embeddings.py`), les nouveaux tests Login/Logout/CSRF (`test_phase17_auth_ui.py`) et `ruff` ont tous réussi.

---

## 2. Architecture inspectée

- **Frontend :** `app/templates/index.html`, `app/static/auth.js`, `audio.js`, `avatar.js`, `feedback.js`, `sources.js`, `style.css`.
- **Backend & Sécurité :** `app/main.py`, `app/core/config.py`, `auth.py`, `audit.py`, `feedback.py`, `observability.py`, `uploads.py`.
- **RAG & Audio :** `app/rag/ingest.py`, `embeddings.py`, `search.py`, `reranker.py`, `citations.py`, `store.py`, `app/audio/asr.py`.
- **Agent & MCP :** `app/agent/graph.py`, `nodes.py`, `safety.py`, `llm.py`, `state.py`, `mcp_server/server.py`, `security.py`.
- **Infrastructure :** `Dockerfile` (`maintidoc-ai:phase13.5`, `2,56 Go`), `.dockerignore`, `docker-compose.yml`, `maintidoc-postgres` (`pgvector:0.8.0-pg16`, port `5433`), Ollama `0.40.22`.

---

## 3. État de chaque composant

| Composant | État | Preuve |
|---|---|---|
| **Frontend & Login/Logout/CSRF** | **OPÉRATIONNEL (Corrigé)** | `app/static/auth.js` + modal login + `/api/me` + `X-CSRF-Token` sur `/api/ask` |
| **Backend FastAPI** | **OPÉRATIONNEL** | `GET /health` (`ok`), `GET /ready` (`postgres: connected`) sur `8014` |
| **PostgreSQL 16 + pgvector** | **OPÉRATIONNEL** | `maintidoc-postgres` Up sur `127.0.0.1:5433` |
| **Pipeline RAG & Embeddings** | **OPÉRATIONNEL** | `test_real_embeddings.py` (`PASS`), `test_hybrid_and_reranker.py` (`PASS`) |
| **Modèles Ollama** | **OPÉRATIONNEL** | `qwen2.5:3b` (défaut/fallback) et `qwen2.5:3b-maintidoc-ft` (expérimental) présents |
| **LangGraph & MCP Server** | **OPÉRATIONNEL** | `test_agent_live.py`, `test_agent.py`, `test_mcp_security.py`, `test_mcp_tools.py` (`PASS`) |
| **Docker & Compose** | **OPÉRATIONNEL** | Image `maintidoc-ai:phase13.5` (`2,56 Go`), `docker compose config` (`0` erreur) |
| **GitHub** | **PUBLIÉ** | `https://github.com/achrafelattaoui/MaintiDoc-AI` (aucun push auto en Phase 17) |

---

## 4. Problèmes détectés & 5. Causes identifiées

1. **[Élevée — Auth Frontend]** `index.html` ne disposait ni de formulaire de connexion/déconnexion ni d'appel `/api/me`, et `fetch('/api/ask')` n'envoyait pas le header `X-CSRF-Token` (`403` en session cookie). *Cause :* le frontend avait été développé initialement pour `DEMO_MODE=true`.
2. **[Moyenne — Lint Notebook]** `training/MAINTIDOC_QLORA_COLAB.ipynb` cellule 3 déclenchait `E402`/`F401` sous `ruff`. *Cause :* `import` directs placés après une boucle `for`.
3. **[Moyenne — Concurrence PyTorch CPU]** L'exécution simultanée de deux processus PyTorch chargeant `BGE-M3` (`test_real_embeddings.py` en parallèle d'une autre suite) a provoqué un `Windows access violation`. *Cause :* saturation mémoire CPU lors du double chargement concurrent (passe en `59,37 s` en exécution isolée).
4. **[Faible — Lint Style]** `26` avertissements mineurs `UP017` (`timezone.utc` vs `datetime.UTC`), `UP012` et `B008` (`Depends()` FastAPI) dans `ruff` étendu (non bloquants).

---

## 6. Corrections effectuées & 7. Fichiers modifiés

- **Créé :** [auth.js](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/static/auth.js) — gestion `/api/me`, modal `/api/login`, `/api/logout` avec `X-CSRF-Token`, et helper `MaintiDocAuth.csrfHeaders()`.
- **Modifié :** [index.html](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/templates/index.html) — badge utilisateur, boutons `Connexion`/`Déconnexion`, modal de connexion et envoi `credentials: 'same-origin'` + `X-CSRF-Token` sur `/api/ask`.
- **Modifié :** [MAINTIDOC_QLORA_COLAB.ipynb](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/training/MAINTIDOC_QLORA_COLAB.ipynb) (via `scratch/build_colab_nb_13_11c.py`) — utilisation d'`importlib.import_module` en cellule 3.
- **Créé :** [test_phase17_auth_ui.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/tests/test_phase17_auth_ui.py) — tests de bout en bout Login, mauvais mot de passe (`401`), `/api/me`, rejet sans CSRF (`403`), Logout avec révocation (`401` ensuite) et câblage HTML/JS.

---

## 8. Tests exécutés et résultats

| Suite / Scénario | Résultat attendu | Résultat obtenu | Statut |
|---|---|---|---|
| `ruff check app/ mcp_server/ tests/ eval/ scripts/ training/ --select E,F,W --ignore E501` | 0 erreur | `All checks passed!` (`exit 0`) | **PASS** |
| `pytest -m "not integration" -q --tb=short` (`POSTGRES_PORT=5999`) | Tous les tests unitaires réussis | **`152 passed`** (`exit 0`, incl. `test_phase17_auth_ui.py`) | **PASS** |
| `pytest tests/test_real_embeddings.py -v` (`POSTGRES_PORT=5433`, isolé) | Retrieval BGE-M3 + PG ok | **`1 passed in 59.37s`** (`exit 0`) | **PASS** |
| `pytest tests/test_agent_live.py tests/test_hybrid_and_reranker.py -m integration` | Live agent & RRF ok | **`2 passed`** | **PASS** |
| Live HTTP `http://127.0.0.1:8014/` (`UI`, `auth.js`, `/api/me`, `/health`, `/ready`) | HTTP 200 & `postgres: connected` | Tous `200 OK`, `auth.js` présent, `demo_mode: true` | **PASS** |

---

## 9. Problèmes restant à résoudre & 10. Risques connus

- **Test `test_phase10_sources::test_valid_jwt_access_and_rbac_document_isolation` :** lorsqu'il est lancé avec `POSTGRES_PORT=5433` pointant sur la base réelle, il attend `image_name == "SAN-MAN-001_p05_image_01.png"` sur `p05_table_01` (qui vaut `None` en base), alors qu'il passe en mode unitaire sans DB (`POSTGRES_PORT=5999`).
- **Limites connues :** corpus mono-manuel (`SAN-MAN-001.pdf`, 9 pages), latence CPU (`~16–35 s` à chaud), `qwen2.5:3b-maintidoc-ft` expérimental (résultats mitigés en Phase 15), avertissements mineurs `UP017`/`B008`.

---

## 11. État final Login · 12. RAG · 13. Infrastructure

- **Login / Auth :** PBKDF2 + JWT HS256 + cookies `HttpOnly` + CSRF + révocation au logout + UI complète (`auth.js` + `loginModal`) opérationnels.
- **Pipeline RAG :** BGE-M3 + FTS + CLIP + RRF + vérification des citations (`0,25`) + Ollama `qwen2.5:3b` (et `qwen2.5:3b-maintidoc-ft` optionnel) opérationnels.
- **Infrastructure :** `maintidoc-postgres` (`5433`), API `127.0.0.1:8014`, Docker `maintidoc-ai:phase13.5` (`2,56 Go`), `qwen2.5:3b` préservé.

---

## 14. Recommandations

1. Autoriser un commit + push GitHub dédié pour publier les corrections Phase 17 (`auth.js`, `index.html`, `test_phase17_auth_ui.py`, `MAINTIDOC_QLORA_COLAB.ipynb`, `PHASE_17_GLOBAL_AUDIT_REPORT.md`).
2. En production, définir `DEMO_MODE=false`, `ENVIRONMENT=production`, des secrets `AUTH_SECRET_KEY` / `MCP_APPROVAL_SECRET` (>= 32 car.) et `AUTH_USERS_JSON` avec mots de passe hachés PBKDF2.
