# Audit Global Indépendant de MaintiDoc AI (Phases 1 à 12)

**Date :** 2026-12-21  
**Verdict global :** **`READY WITH CONDITIONS`**

---

## 1. Résumé exécutif

MaintiDoc AI présente une architecture modulaire cohérente couvrant le RAG hybride (`BGE-M3` + `PostgreSQL FTS` + `CLIP ViT-B/32` + `RRF`), l'orchestration `LangGraph` (`interrupt()`), le serveur MCP `stdio` sécurisé (`HMAC-SHA256` + idempotence), l'authentification `JWT HS256` + `CSRF` + `RBAC`, les citations interactives (Phase 10), le feedback utilisateur + dashboard qualité (Phase 11), l'avatar `MaintiDoc AI` (Phase 9.1) et la transcription vocale locale `faster-whisper` (Phase 12).

La suite automatisée hors intégration est verte à **100 % (`142 passed, 0 failed`)** et `ruff` ne rapporte **aucune erreur**. Cependant, l'audit direct des services et configurations a révélé un bogue concret sur la sonde `/ready` (`503` dû à un appel à `store._get_connection()` inexistant), une divergence de configuration `DEMO_MODE` dans `index.html`, l'absence du PDF source `SAN-MAN-001` dans l'image Docker (`legacy/` exclu), et 5 processus Uvicorn concurrents actifs sur l'hôte. Le projet est donc **`READY WITH CONDITIONS`** avant la Phase 13 / mise en production.

---

## 2. Architecture réellement observée

- **API & Web (`app/main.py`, `app/templates/index.html`, `app/static/`) :** FastAPI servant l'interface vanilla HTML/CSS/JS (`avatar.js`, `sources.js`, `feedback.js`, `audio.js`) et 23 routes REST uniques (auth, `/api/ask`, `/api/approve`, `/api/documents/*`, `/api/images/*`, `/api/feedback/*`, `/api/audio/transcribe`, `/api/telegram/webhook`, `/health`, `/ready`, `/metrics`).
- **Sécurité & Gouvernance (`app/core/`) :** `config.py` (`pydantic-settings`), `auth.py` (`PBKDF2` + `JWT HS256` + rate-limit login), `audit.py` (JSONL pseudonymisé + `UserQuotaLimiter`), `observability.py` (LangSmith optionnel + Prometheus `METRICS`), `feedback.py` (`FeedbackStore`), `uploads.py` (validation fichiers).
- **RAG & Embeddings (`app/rag/`) :** `ingest.py` (`PyMuPDF` + OCR), `embeddings.py` (`BGE-M3` 1024-d, `CLIP ViT-B/32` 512-d), `search.py` (RRF 3 canaux), `reranker.py` (`BGE-Reranker-v2-m3` optionnel), `citations.py`, `store.py` (`PgVectorStore`).
- **Agent (`app/agent/`) :** `graph.py` (9 nœuds `LangGraph` + `MemorySaver`), `nodes.py`, `safety.py` (`risk_gate` + `detect_unanswerable_mismatch`), `llm.py` (`OllamaClient`), `state.py`, `tools.py`.
- **Audio (`app/audio/asr.py`) :** `ASREngine` Protocol + `FasterWhisperEngine` (`faster-whisper==1.2.1`, `ctranslate2==4.9.4`, `av==18.1.1`).
- **MCP (`mcp_server/`) :** `server.py` (JSON-RPC 2.0 `stdio`) & `security.py`.
- **Packages vides détectés :** `app/api/__init__.py` et `app/workflow/__init__.py` (reliquats sans modules).

---

## 3. État de chaque phase (1 à 12)

| Phase | Objet | État réel constaté |
| :---: | :--- | :--- |
| **1–4** | Cadrage, ingestion PDF, PGVector, benchmark 5 stratégies | **Opérationnel** (`1` doc, `59` chunks, `6` images indexés dans `maintidoc-postgres`) |
| **5** | Sécurité & Gouvernance (RBAC, HMAC, `risk_gate`, audit) | **Opérationnel** (`test_security_governance.py` + `test_mcp_security.py` verts) |
| **6–7** | Évaluation `test` & stabilisation `val` (`num_predict=180`, abstention, multimodal) | **Opérationnel** (`86,96 %` behavior match, `100 %` citation validity sur `val`) |
| **8** | JWT HS256, LangSmith, MLflow, Telegram, Docker, CI/CD, Docs | **Opérationnel avec conditions** (`Dockerfile` à tester sur hôte Docker ; `/ready` en défaut `503`) |
| **9–9.1** | Avatar `MaintiDoc AI` (4 états, fallback SVG, responsive) | **Validé** dans Chrome CDP (`VALIDATED`) |
| **10** | Citations interactives, extraits, PDF `#page=N`, images RBAC | **Validé** dans Chrome CDP et par `test_phase10_sources.py` (`6/6`) |
| **11** | Feedback utilisateur (`👍`/`👎`), migration `007`, dashboard `responsables` | **Validé** dans Chrome CDP + PostgreSQL et par `test_phase11_feedback.py` |
| **12** | ASR `faster-whisper` (`small` INT8), validation WAV/MP3/M4A/WebM, UI micro | **Validé** dans Chrome CDP + `faster-whisper` réel et par `test_phase12_audio.py` |

---

## 4. Résultats des tests (exécutés durant cet audit)

- `pytest -m "not integration" -q --tb=short` : **142 passed, 0 failed** (`24 min 49 s`).
- `ruff check app/ mcp_server/ tests/ eval/ --select E,F,W --ignore E501` : **All checks passed!** (`0` erreur).
- *Note :* Les tests marqués `@pytest.mark.integration` n'ont pas été relancés dans cette session d'audit sans écriture ; les validations navigateur réelles (Chrome CDP) ont été effectuées en Phases 9.1, 10, 11 et 12.

---

## 5. Résultats de l'audit sécurité

- **Points conformes :** `JWT HS256` strict (`alg` vérifié, `exp`, `jti`), double-submit `CSRF`, rate-limit `/api/login` (`429`), RBAC PostgreSQL (`access_groups && user_groups`), `risk_gate` déterministe, jetons MCP HMAC (`TTL 300 s`) + `consumed_tokens`, validation magic bytes audio + suppression `finally:` des fichiers temporaires, headers `X-Content-Type-Options`, `X-Frame-Options: SAMEORIGIN`, `Cache-Control: no-store`, logs JSONL pseudonymisés sans secrets.
- **Points à surveiller :** stockage en mémoire processus pour `_REVOKED_JTIS`, `_FAILED_LOGINS`, `_quota_limiter`, `_pending_approvals` et `MemorySaver` (incompatible multi-workers sans Redis).

---

## 6. Résultats de l'audit base de données (`maintidoc-postgres`)

- **Extension :** `vector 0.7.4` active.
- **Données actuelles :** `documents=1`, `text_chunks=59`, `image_items=6`, `tickets=4`, `approvals=0`, `user_feedback=0`.
- **Indexation :** **29 index** actifs (`HNSW` sur embeddings BGE-M3 et CLIP, `GIN` sur `access_groups`, `tsvector` FR/simple, `uq_user_feedback_response_user` sur `user_feedback`). Intégrité référentielle et migrations `001..007` cohérentes.

---

## 7. Résultats de l'audit IA et performances

- **Mesures réelles observées (Phases 4–7 & 12) :**
  - Retrieval `val` (`n=21`) : `lexical_only` Top-1 `85,7 %` (`107,6 ms`), `exp2_fast_code_reranker` `nDCG@5 0,8890` (`1 172,3 ms`).
  - Agent complet (`val`, `n=23`) : `behavior_match_rate 86,96 %`, `faithfulness 0,6373`, `citation_validity 100 %`, latence médiane CPU **`37,0 s`** (`qwen2.5:3b`).
  - ASR CPU (`faster-whisper-small-int8`, `3,42 s` audio FR) : **`7 481 ms`** (`tiny`/`base` : `~2,5–2,6 s` mais erreurs sur codes techniques).
- **Goulots d'étranglement confirmés :** inférence LLM `qwen2.5:3b` sur CPU (`~35–37 s/requête`) et chargement à froid des modèles HuggingFace (`BGE-M3` + `CLIP` + `faster-whisper-small`).

---

## 8. Problèmes confirmés

| Gravité | Composant / Fichier | Preuve technique | Impact | Recommandation |
| :--- | :--- | :--- | :--- | :--- |
| **ÉLEVÉE** | `/ready` dans [main.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/main.py#L410-L418) | Appel `store._get_connection()` alors que [store.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/rag/store.py#L24) définit `get_connection()`. Probe `http://127.0.0.1:8014/ready` -> `503`. | Les orchestrateurs (Docker/K8s) considèrent l'API non prête même quand PostgreSQL répond. | Remplacer `_get_connection()` par `get_connection()` et ajouter un test unitaire sur `/ready`. |
| **ÉLEVÉE** | Processus hôte (ports `8010–8014` & `8000`) | 5 daemons Uvicorn actifs simultanément (`8010`–`8014`, dont `8010`/`8011` obsolètes) + port `8000` pris par `com.docker.backend.exe`. | Surconsommation RAM et confusion de port. | Arrêter les anciens daemons `8010–8013` et unifier sur un seul port configuré. |
| **MOYENNE** | [Dockerfile](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/Dockerfile#L36-L41) & [index.html](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/templates/index.html) | `Dockerfile` exclut `legacy/` (où réside le PDF `SAN-MAN-001`) ; `index.html` pré-remplit `#userGroups` avec `techniciens_stockage,responsables` alors que `DEMO_MODE` n'accorde que `techniciens_stockage`. | En Docker, `/api/documents/SAN-MAN-001/pdf` renverra `404` ; en démo UI, cliquer *Interroger* sans éditer les groupes provoque un `403`. | Copier le PDF source dans `data/raw/` (ou monter le volume) et aligner la valeur par défaut `#userGroups` sur `techniciens_stockage`. |
| **MOYENNE** | État en mémoire (`auth.py`, `audit.py`, `main.py`, `MemorySaver`) | `_REVOKED_JTIS`, `_FAILED_LOGINS`, `_pending_approvals`, `_quota_limiter` stockés en RAM locale. | Empêche le passage à plusieurs workers Uvicorn. | Externaliser vers Redis ou PostgreSQL avant montée en charge multi-workers. |
| **FAIBLE** | [main.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/main.py) & [check_all.ps1](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/scripts/check_all.ps1) | `HTTP_413_REQUEST_ENTITY_TOO_LARGE` déprécié (warning Starlette) ; `check_all.ps1` affiche un compteur codé en dur obsolète (`74 tests`) ; packages vides `app/api/`, `app/workflow/`. | Dette mineure de maintenance. | Utiliser `HTTP_413_CONTENT_TOO_LARGE`, nettoyer les dossiers vides et actualiser `check_all.ps1`. |

---

## 9. Risques potentiels, dette technique & recommandations priorisées

1. **P0 (Avant Phase 13 / Staging) :** Corriger `store.get_connection()` dans `/ready`, arrêter les 4 serveurs Uvicorn obsolètes (`8010–8013`), aligner `#userGroups` en `DEMO_MODE`, et inclure le PDF `SAN-MAN-001` dans l'image/volume Docker.
2. **P1 (Optimisation Phase 13) :** Déployer sur profil `GPU` (`qwen2.5vl:7b` + `faster-whisper` GPU) pour ramener la latence totale sous `5 s`, et pré-cacher les poids HuggingFace dans le build Docker.
3. **P2 (Scalabilité) :** Externaliser révocation JWT / quotas / checkpoints LangGraph hors mémoire locale (`Redis` / `PostgreSQL`).

---

## 10. Verdict final

**`READY WITH CONDITIONS`**

Le socle fonctionnel (Phases 1 à 12) est complet, cohérent, sécurisé et validé par **142/142 tests hors intégration** et `ruff` sans erreur. La transition vers la Phase 13 et le déploiement reste conditionnée à la correction de la sonde `/ready`, à la mise à disposition du PDF source dans l'environnement Docker, à l'assainissement des processus locaux et au passage sur profil GPU pour la latence.
