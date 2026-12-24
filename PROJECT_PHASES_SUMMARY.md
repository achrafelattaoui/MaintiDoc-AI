# MaintiDoc AI — Synthèse Globale du Projet (Phases 1 à 17)

Ce document regroupe en une seule synthèse l'ensemble des phases de conception, développement, sécurité, évaluation, optimisation Docker, Fine-Tuning QLoRA, publication GitHub et audit final de **MaintiDoc AI**.

---

## 1. Architecture & Pipeline RAG Multimodal (Phases 1 à 4)

- **Objectif :** Assistant documentaire multimodal et agentique dédié à la maintenance industrielle, 100 % local et souverain.
- **Corpus de référence :** Manuel `SAN-MAN-001 v1.1` (équipement `SAN-LAB-2000`, 9 pages, 59 chunks textuels et 6 figures extraites).
- **Stack :** Python 3.11, FastAPI, Uvicorn, PostgreSQL 16 + `pgvector`, LangGraph (`MemorySaver`, `interrupt()`), PyMuPDF, Ollama.
- **Retrieval hybride (`RRF` 3 canaux) :**
  - Dense : `BAAI/bge-m3` (`1024` dimensions).
  - Lexical : PostgreSQL Full-Text Search (`french`).
  - Visuel : `sentence-transformers/clip-ViT-B-32` (`512` dimensions).
  - Reranker optionnel : `BAAI/bge-reranker-v2-m3` (`RERANK_ENABLED=false` par défaut ; `nDCG@5` `0,9453` sur `val`, `exp3_bge_top6_len256` `0,9187` en `19,96 s`).
- **Serveur MCP (`mcp_server/server.py`) :** JSON-RPC 2.0 sur `stdio` pour la consultation d'historique et la création de tickets.

---

## 2. Sécurité, Gouvernance & Stabilisation (Phases 5 à 8)

- **Contrôle d'accès & Authentification :** Hachage PBKDF2, JWT HS256 en cookie `HttpOnly`, protection CSRF (`X-CSRF-Token`), limitation de débit sur `/api/login`, mode `DEMO_MODE` séparé.
- **RBAC SQL & Garde-fous :** Filtrage SQL `access_groups && user_groups`, `risk_gate` déterministe bloquant toute opération critique (failover, suppression LUN/volume), validation humaine obligatoire via LangGraph `interrupt()`.
- **Sécurité MCP :** Jetons HMAC-SHA256 (TTL `300 s`), idempotence par empreinte SHA-256 (`consumed_tokens`).
- **Vérification des preuves :** Recoupement lexical (`seuil 0,25`) retirant les citations non soutenues.
- **Évaluation & Stabilisation (`eval/gold_v2.jsonl`, 115 scénarios : `72` train / `23` val / `20` test gelé) :**
  - `val` post-stabilisation (Phase 7) : *Behavior match* `86,96 %`, *Citation validity* `100 %`, *Token F1* `0,3231`, *Faithfulness* `0,6373`, *Hallucination rate* `4,35 %`.

---

## 3. Expérience Utilisateur & Modalité Audio (Phases 9 à 12)

- **Avatar MaintiDoc AI (Phase 9) :** Composant SVG réutilisable avec 4 états visuels (`idle`, `thinking`, `responding`, `error`) et support `prefers-reduced-motion`.
- **Citations interactives (Phase 10) :** Panneau/modal de consultation directe des sources PDF (page ciblée), extraits surlignés et figures techniques.
- **Feedback utilisateur (Phase 11) :** Boutons 👍 / 👎 avec catégorisation et dashboard qualité réservé au rôle `responsables` (migration `007_user_feedback.sql`).
- **Speech-to-Text (Phase 12) :** Transcription vocale locale CPU INT8 via `faster-whisper` (`small`, multilingue FR / AR / Darija, décodage PyAV sans `ffmpeg` externe, validation MIME/signature).

---

## 4. Optimisation Docker & Performance (Phases 12.2 à 13.5)

- **Réduction d'image de `76,5 %` :** passage de `10,9 Go` (`maintidoc-ai:phase12.2`) à **`2,56 Go`** (`maintidoc-ai:phase13.5`) par remplacement de PyTorch CUDA (`~5,48 Go` de libs `nvidia`/`triton`/`cuda` inutiles sur CPU) par `torch 2.16.0+cpu`.
- **Runtime validé :** utilisateur non-root (`uid=10001`), `/health` `200`, `/ready` `200` (`503` si DB down), RAM au repos `90,69 MiB`, RAM modèles chargés `805,4 MiB`, latence RAG froide `83,21 s` / chaude `16,06 s` sur `AL-01`, `docker compose` avec `OLLAMA_MODEL=qwen2.5:3b` et volume `maintidoc_hf_cache`.

---

## 5. Fine-Tuning QLoRA, Intégration Ollama & Évaluation `Test20` (Phases 13 à 15)

- **Dataset ChatML v2 :** `maintidoc_train_v2.jsonl` (`105` exemples), `maintidoc_validation.jsonl` (`23`), `maintidoc_quarantine.jsonl` (`2`), `0` doublon (`>= 0.85`), `0` fuite vers le split `test` gelé (`20` questions).
- **Entraînement QLoRA (Colab GPU temporaire, `training/MAINTIDOC_QLORA_COLAB.ipynb`) :** `Qwen/Qwen2.5-3B-Instruct` en 4-bit NF4, LoRA `r=16`, `alpha=32`, `dropout=0.05`, `lr=1e-4`, `3` epochs, export GGUF `Q4_K_M` (`1,93 Go`).
- **Intégration locale Ollama (Phase 14) :** Tag `qwen2.5:3b-maintidoc-ft` (`1.9 GB`) créé tout en conservant `qwen2.5:3b` (`1.9 GB`) comme fallback.
- **Benchmark comparatif `Test20` (`n=20`, Phase 15 — `PASS WITH CONDITIONS`) :**

| Indicateur | Base (`qwen2.5:3b`) | Fine-Tuné (`qwen2.5:3b-maintidoc-ft`) | Écart |
|---|---:|---:|---:|
| Exactitude / Pertinence / Fidélité (0–5) | `3,30` / `4,20` / `3,95` | `3,15` / `4,00` / `3,75` | `-0,15` / `-0,20` / `-0,20` |
| Token F1 moyen | `0,2832` | **`0,3581`** | **`+0,0749` (+26,4 %)** |
| Réponses correctes / Hallucinations | **`12 / 20`** / **`2 / 20`** | `9 / 20` / `3 / 20` | `-3` / `+1` |
| Temps moyen de réponse | `37,041 s` | **`28,189 s`** | **`-23,9 %`** |

*Décision :* `qwen2.5:3b` reste le modèle par défaut en production ; `qwen2.5:3b-maintidoc-ft` reste disponible à titre expérimental (`OLLAMA_MODEL=qwen2.5:3b-maintidoc-ft`).

---

## 6. Publication GitHub & Audit Final (Phases 16 à 17)

- **Dépôt GitHub :** https://github.com/achrafelattaoui/MaintiDoc-AI (`.env`, `*.gguf`, `logs/`, `data/raw/`, `data/processed/` exclus via `.gitignore`, `0` secret).
- **Corrections finales (Phase 17) :**
  - Ajout de l'interface complète **Login / Logout / session `/api/me` + `X-CSRF-Token`** ([auth.js](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/static/auth.js), [index.html](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/templates/index.html), [test_phase17_auth_ui.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/tests/test_phase17_auth_ui.py)).
  - Correction lint cellule 3 du notebook Colab (`ruff` : **0 erreur** sur tout le dépôt).
- **Validation finale :** `152/152` tests unitaires réussis, tests d'intégration (`test_real_embeddings.py`, `test_agent_live.py`, `test_hybrid_and_reranker.py`) réussis, `ruff` clean, serveur live opérationnel sur PostgreSQL `5433` et Ollama local.
