# 17 — Index Central des Fichiers du Projet

Cet index recense l'organisation des dossiers et fichiers clés de **MaintiDoc AI** avec leur rôle réel et un lien vers le guide détaillé correspondant.

## 1. Racine du projet
| Fichier / Dossier | Rôle | Guide |
|---|---|---|
| `docker-compose.yml` | Orchestration `postgres`, `api`, `telegram_bot`, `whatsapp_bot` | [13_DOCKER_INFRASTRUCTURE.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/docs/technical_guide/13_DOCKER_INFRASTRUCTURE.md) |
| `Dockerfile` | Image conteneurisée non-root (`10001`) de `maintidoc-api` | [13_DOCKER_INFRASTRUCTURE.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/docs/technical_guide/13_DOCKER_INFRASTRUCTURE.md) |
| `pyproject.toml` | Dépendances Python, configuration Pytest et Ruff | [14_TESTS_EVALUATION.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/docs/technical_guide/14_TESTS_EVALUATION.md) |
| `.env.example` | Modèle documenté des variables d'environnement (sans secrets) | [13_DOCKER_INFRASTRUCTURE.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/docs/technical_guide/13_DOCKER_INFRASTRUCTURE.md) |
| `.gitignore` | Exclusion des secrets (`.env`), poids GGUF, caches et logs | [13_DOCKER_INFRASTRUCTURE.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/docs/technical_guide/13_DOCKER_INFRASTRUCTURE.md) |

## 2. Backend & Cœur Applicatif (`app/`)
| Fichier | Rôle | Guide |
|---|---|---|
| `app/main.py` | Point d'entrée FastAPI, routes API, lifespan, middlewares | [03_BACKEND_FASTAPI.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/docs/technical_guide/03_BACKEND_FASTAPI.md) |
| `app/core/config.py` | Configuration centralisée via variables d'environnement | [03_BACKEND_FASTAPI.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/docs/technical_guide/03_BACKEND_FASTAPI.md) |
| `app/core/auth.py` | Authentification JWT, hachage mots de passe, cookies, CSRF, rate-limit | [08_AUTHENTICATION_SECURITY.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/docs/technical_guide/08_AUTHENTICATION_SECURITY.md) |
| `app/core/auth_store.py` | Persistance PostgreSQL des comptes `users` et `sessions` | [08_AUTHENTICATION_SECURITY.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/docs/technical_guide/08_AUTHENTICATION_SECURITY.md) |
| `app/core/audit.py` | Journalisation d'audit pseudonymisée, rédaction secrets et quotas | [08_AUTHENTICATION_SECURITY.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/docs/technical_guide/08_AUTHENTICATION_SECURITY.md) |
| `app/core/uploads.py` | Validation des fichiers uploadés (magic bytes + assainissement) | [08_AUTHENTICATION_SECURITY.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/docs/technical_guide/08_AUTHENTICATION_SECURITY.md) |
| `app/audio/asr.py` | Validation audio et transcription locale Faster-Whisper (`INT8`) | [11_AUDIO_TRANSCRIPTION.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/docs/technical_guide/11_AUDIO_TRANSCRIPTION.md) |
| `app/agent/` | Graphe conversationnel LangGraph, routage outils MCP et RAG | [04_AI_AGENT_LANGGRAPH.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/docs/technical_guide/04_AI_AGENT_LANGGRAPH.md) |
| `app/rag/ingest.py` | Extraction PDF multimodale (texte, `table_row`, images, OCR) | [12_DOCUMENT_INGESTION.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/docs/technical_guide/12_DOCUMENT_INGESTION.md) |
| `app/rag/store.py` | Requêtes PostgreSQL + pgvector (hybride, RBAC) | [05_RAG_PIPELINE.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/docs/technical_guide/05_RAG_PIPELINE.md) |
| `app/rag/` (autres modules) | Embeddings BGE-M3/CLIP, retrieval RRF, reranking et client Ollama | [05_RAG_PIPELINE.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/docs/technical_guide/05_RAG_PIPELINE.md), [06_AI_MODELS_OLLAMA.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/docs/technical_guide/06_AI_MODELS_OLLAMA.md) |

## 3. Frontend Web (`app/templates/` & `app/static/`)
| Fichier | Rôle | Guide |
|---|---|---|
| `app/templates/index.html` | Interface HTML principale (chat, login, citations, audio, dashboard) | [02_FRONTEND.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/docs/technical_guide/02_FRONTEND.md) |
| `app/static/app.js` | Contrôleur chat, envoi requêtes RAG, avatar et approbation HITL | [02_FRONTEND.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/docs/technical_guide/02_FRONTEND.md) |
| `app/static/auth.js` | Login, Logout, vérification `/api/me` et injection CSRF | [02_FRONTEND.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/docs/technical_guide/02_FRONTEND.md) |
| `app/static/sources.js` | Citations cliquables et modale d'inspection PDF / images | [02_FRONTEND.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/docs/technical_guide/02_FRONTEND.md) |
| `app/static/feedback.js` | Envoi des feedbacks utilisateur et vue Dashboard responsables | [02_FRONTEND.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/docs/technical_guide/02_FRONTEND.md) |
| `app/static/audio.js` | Enregistrement micro `MediaRecorder`, import audio et édition texte | [11_AUDIO_TRANSCRIPTION.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/docs/technical_guide/11_AUDIO_TRANSCRIPTION.md) |

## 4. Base de Données (`db/migrations/`)
| Fichier | Rôle | Guide |
|---|---|---|
| `001_initial_schema.sql` | Tables `documents`, `text_chunks`, `image_items` + `pgvector` | [07_DATABASE.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/docs/technical_guide/07_DATABASE.md) |
| `002_denormalize_access_groups.sql` | Dénormalisation `access_groups` pour filtrage RBAC rapide | [07_DATABASE.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/docs/technical_guide/07_DATABASE.md) |
| `003_hybrid_search.sql` | Support Full-Text Search (`tsvector` + index GIN) | [07_DATABASE.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/docs/technical_guide/07_DATABASE.md) |
| `004_track_embedding_models.sql` | Traçabilité des modèles d'embeddings | [07_DATABASE.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/docs/technical_guide/07_DATABASE.md) |
| `005_allow_table_row_element_type.sql` | Support des lignes de tableaux `table_row` | [07_DATABASE.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/docs/technical_guide/07_DATABASE.md) |
| `006_mcp_tickets_and_approvals.sql` | Tables `tickets` et `approvals` (MCP HITL) | [10_MCP_SERVER.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/docs/technical_guide/10_MCP_SERVER.md) |
| `007_user_feedback.sql` | Table `user_feedback` | [07_DATABASE.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/docs/technical_guide/07_DATABASE.md) |
| `008_web_auth_users_sessions.sql` | Tables `users` et `sessions` (auth web persistante) | [08_AUTHENTICATION_SECURITY.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/docs/technical_guide/08_AUTHENTICATION_SECURITY.md) |

## 5. Intégrations Externes (`mcp_server/`, `telegram_bot/`, `whatsapp_bot/`)
| Fichier | Rôle | Guide |
|---|---|---|
| `mcp_server/server.py` | Serveur MCP stdio et 3 outils (`get_equipment_history`, `get_open_tickets`, `create_ticket`) | [10_MCP_SERVER.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/docs/technical_guide/10_MCP_SERVER.md) |
| `mcp_server/security.py` | Signatures HMAC, hash contenu, idempotence, vérification tokens HITL | [10_MCP_SERVER.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/docs/technical_guide/10_MCP_SERVER.md) |
| `telegram_bot/` (`main.py`, `config.py`, `access_control.py`, `handlers.py`, `api_client.py`, `message_formatter.py`, `Dockerfile`) | Service Long Polling Telegram (`@MaintiDocAI_bot`), liste blanche et relais FastAPI | [09_TELEGRAM_BOT.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/docs/technical_guide/09_TELEGRAM_BOT.md) |
| `whatsapp_bot/` (`main.py`, `config.py`, `security.py`, `queue_store.py`, `api_client.py`, `meta_client.py`, `Dockerfile`) | Service Webhook Meta Cloud API, HMAC SHA-256, file SQLite WAL persistante | [01_ARCHITECTURE.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/docs/technical_guide/01_ARCHITECTURE.md) |

## 6. Scripts, Évaluation, Tests & Fine-Tuning (`scripts/`, `eval/`, `tests/`, `training/`)
| Dossier / Fichier | Rôle | Guide |
|---|---|---|
| `scripts/` (`ask.py`, `check_corpus.py`, `ingest_corpus.py`, `benchmark_models.py`, `compare_with_legacy.py`, `record_demo.py`, `reset_demo.py`, `*.ps1`) | Outils CLI d'ingestion, test, benchmark et sauvegarde DB | [16_SCRIPTS_DEVELOPMENT_TOOLS.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/docs/technical_guide/16_SCRIPTS_DEVELOPMENT_TOOLS.md) |
| `eval/` (`gold.jsonl`, `gold_v2.jsonl`, `metrics.py`, `run_evaluation.py`, etc.) | Évaluation quantitative RAG et suivi MLflow | [14_TESTS_EVALUATION.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/docs/technical_guide/14_TESTS_EVALUATION.md) |
| `tests/` (`test_phase17_auth_ui.py`, etc.) | Suite Pytest (`203 passed` en non-intégration) | [14_TESTS_EVALUATION.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/docs/technical_guide/14_TESTS_EVALUATION.md) |
| `training/` (`train_qlora_qwen25_v2.py`, `train_qlora_qwen25.py`, `Modelfile.maintidoc-ft`, `requirements-qlora.txt`, `outputs/*.gguf`) | Pipeline QLoRA et packaging GGUF pour Ollama (`MAINTIDOC_QLORA_COLAB.ipynb` absent sur disque) | [15_QLORA_FINE_TUNING.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/docs/technical_guide/15_QLORA_FINE_TUNING.md) |
