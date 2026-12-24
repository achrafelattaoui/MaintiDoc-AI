# 19 — Flux de Bout en Bout (End-to-End Workflows)

Ce document décrit les parcours complets de bout en bout à travers les différentes couches de MaintiDoc AI.

## 1. Connexion & Déconnexion Web (Login / Logout)
```
Navigateur (auth.js) ──POST /api/login──▶ FastAPI (app/main.py)
                                              │
                                              ▼
                                      authenticate_user (auth.py)
                                      ├─ check_login_rate_limit
                                      ├─ PostgresAuthStore.get_user_by_identifier
                                      └─ verify_password
                                              │
                                              ▼
                                      create_session_token (JWT + jti)
                                      ├─ PostgresAuthStore.record_session (table sessions)
                                      └─ set_auth_cookies (HttpOnly + CSRF)
```
Au **Logout** (`POST /api/logout`) : `revoke_session` -> `PostgresAuthStore.revoke_session` marque le `jti` comme révoqué en base PostgreSQL et `clear_auth_cookies` efface les cookies navigateur.

## 2. Question Technique Web (Texte -> RAG -> Citations)
```
index.html + app.js
   │ (POST /api/ask + Cookie JWT + Header CSRF)
   ▼
FastAPI (get_current_user -> access_groups RBAC)
   │
   ▼
Agent LangGraph
   │
   ▼
RAG Hybride (app/rag/store.py + PostgreSQL pgvector)
   ├─ Filtrage RBAC sur access_groups
   ├─ Embedding requête BGE-M3 (1024D) + CLIP (512D)
   ├─ Recherche cosinus pgvector + Full-Text Search GIN
   ├─ Fusion RRF + Reranking (BGE-Reranker-v2-m3)
   │
   ▼
Génération Locale Ollama (qwen2.5:3b par défaut)
   │ (Réponse structurée + citations [doc, page, figure])
   ▼
sources.js (citations cliquables + modale PDF/image)
```

## 3. Question Vocale (Audio -> Transcription -> RAG)
1. L'utilisateur enregistre via micro (`MediaRecorder`) ou importe un fichier audio dans `app/static/audio.js`.
2. FastAPI reçoit l'audio, vérifie l'auth/CSRF et valide les *magic bytes* (`validate_audio_upload` dans `app/audio/asr.py`).
3. `FasterWhisperEngine` (`small` `INT8` CPU) transcrit localement l'audio en `TranscriptionResult`.
4. Le texte s'affiche dans le champ du chat pour relecture/correction humaine, puis suit le flux standard `POST /api/ask`.

## 4. Question via Bot Telegram (`@MaintiDocAI_bot`)
```
Utilisateur Telegram ──▶ API Telegram ──(Long Polling)──▶ telegram_bot/handlers.py
                                                              │
                                                  _check_access (liste blanche + UserRateLimiter)
                                                              │
                                                              ▼
                                                  MaintiDocApiClient.ask (JWT)
                                                              │
                                                              ▼
                                                  FastAPI (api:8000/api/ask) ──▶ LangGraph + RAG + Ollama
                                                              │
                                                              ▼
                                                  split_message (<= 4096 chars) ──▶ Réponse Telegram
```

## 5. Question via WhatsApp Meta Cloud API
```
Utilisateur WhatsApp ──▶ Meta Cloud API ──(Webhook HTTPS)──▶ whatsapp_bot (127.0.0.1:8090)
                                                                    │
                                                        1. Validation HMAC SHA-256 (X-Hub-Signature-256)
                                                        2. Contrôle liste blanche (Default Deny)
                                                        3. Enregistrement durable SQLite WAL + HTTP 200 immédiat
                                                                    │
                                                                    ▼ (Worker asynchrone)
                                                        FastAPI (/api/ask) ──▶ LangGraph + RAG + Ollama
                                                                    │
                                                                    ▼
                                                        Meta Graph API ──▶ Réponse WhatsApp + citations
```
*(La gestion `delivery_uncertain` évite les doubles envois en cas de crash entre l'appel Meta et la mise à jour SQLite).*

## 6. Création de Ticket MCP avec Validation Humaine (HITL)
1. L'utilisateur demande la création d'un ticket de maintenance.
2. L'agent LangGraph prépare les arguments (`CreateTicketArgs`) et génère un jeton signé (`generate_approval_token` + `compute_content_hash` dans `mcp_server/security.py`).
3. Le graphe s'interrompt et renvoie une demande d'approbation à l'interface web (`app.js`).
4. L'utilisateur confirme -> `POST /api/tickets/approve` -> `McpServer.execute_tool` vérifie la signature et le hash via `verify_approval_token`, puis `_create_ticket` enregistre le ticket et la preuve d'approbation dans PostgreSQL (`tickets`, `approvals`).

## 7. Ingestion d'un Nouveau Manuel PDF
`scripts/check_corpus.py` (validation PDF) -> `scripts/ingest_corpus.py` -> `DocumentExtractor.extract_document` (`app/rag/ingest.py`) -> calcul SHA-256 + embeddings BGE-M3 / CLIP -> insertion transactionnelle dans `documents`, `text_chunks` (`access_groups`) et `image_items`.
