# MaintiDoc AI

A sovereign, local-first **multimodal and agentic RAG assistant** for industrial maintenance, built with FastAPI, LangGraph, PostgreSQL (`pgvector`), BGE-M3, CLIP, Faster-Whisper, and Ollama.

> **Documentary assistance only — not an autonomous control system.**  
> MaintiDoc AI never executes equipment actions automatically. Critical operations are blocked deterministically, and ticket creation requires explicit human approval.

---

## 1. Industrial Problem

Industrial maintenance technicians need fast, verifiable answers from technical manuals, alarm tables, equipment diagrams, and past incident logs—without sending proprietary manuals or operational data to external cloud LLM APIs.

MaintiDoc AI addresses this by combining:
- **100% local LLM inference** via Ollama (`qwen2.5:3b` / `qwen2.5vl:3b`).
- **Hybrid text + visual retrieval** over indexed manuals (`SAN-MAN-001 v1.1`, `SAN-LAB-2000` pedagogical SAN simulator).
- **Strict evidence verification** and **human-in-the-loop** approval before any ticket creation.

---

## 2. Key Features

- **Hybrid Multimodal RAG:** Dense retrieval (`BAAI/bge-m3`, 1024-d), PostgreSQL Full-Text Search, and visual retrieval (`clip-ViT-B-32`, 512-d) fused with weighted Reciprocal Rank Fusion (RRF), plus optional cross-encoder reranking (`BGE-Reranker-v2-m3`).
- **9-Node LangGraph Agent:** `check_access` → `risk_gate` → `analyze_request` → `retrieve` → `consult_history` → `build_answer` → `verify_evidence` → `human_approval` (`interrupt()`) → `decide`.
- **Interactive Citations & Source Viewer:** Clickable citations linked to document pages, extracted snippets, and technical figures.
- **Speech-to-Text Voice Input:** Local CPU INT8 transcription via `faster-whisper` (`small`) supporting French, Arabic, and Darija.
- **Security & Governance:** PBKDF2 password hashing, HS256 JWT + CSRF protection, SQL-level document RBAC (`access_groups && user_groups`), deterministic `risk_gate`, and HMAC-SHA256 signed + idempotent MCP ticket creation.
- **User Feedback & Quality Dashboard:** Thumbs up/down feedback persisted in PostgreSQL with role-restricted analytics.

---

## 3. Global Architecture

```mermaid
flowchart LR
    U["Technician / Web UI / Audio"] --> API["FastAPI (app/main.py)\nJWT + CSRF + RBAC"]
    API --> G["LangGraph Agent (9 nodes)\napp/agent/graph.py"]
    G --> RG["Deterministic risk_gate"]
    RG --> RET["Hybrid RRF Retrieval\nBGE-M3 + FTS + CLIP"]
    RET -.-> PG[("PostgreSQL 16 + pgvector")]
    G --> MCP["Custom MCP Server (stdio)\nHMAC-SHA256 + Idempotency"]
    G --> OLL["Local Ollama\nqwen2.5:3b"]
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the full component breakdown.

---

## 4. Tech Stack

- **Backend & Orchestration:** Python 3.11, FastAPI, Uvicorn, Pydantic v2, LangGraph (`MemorySaver`, `interrupt()`).
- **Database & Vector Search:** PostgreSQL 16 + `pgvector` (`psycopg`).
- **Embeddings & Reranking:** `BAAI/bge-m3` (1024-d), `sentence-transformers/clip-ViT-B-32` (512-d), optional `BAAI/bge-reranker-v2-m3`.
- **Local LLM Inference:** Ollama (`qwen2.5:3b` default text model, `qwen2.5vl:3b` optional vision model). No external cloud LLM APIs.
- **Speech-to-Text:** `faster-whisper` (INT8 CPU).
- **Document Parsing:** PyMuPDF (`pymupdf`).
- **Packaging:** Multi-stage CPU-only Docker (`2.56 GB`) & Docker Compose.

---

## 5. RAG & Multimodal Pipeline

1. **Ingestion (`app/rag/ingest.py`):** Extracts text, structured tables, and technical figures from PDFs into PostgreSQL (`documents`, `text_chunks`, `image_items`).
2. **Hybrid Search (`app/rag/search.py`):** Runs BGE-M3 cosine similarity, PostgreSQL FTS (`french`), and CLIP visual similarity, then merges rankings via weighted RRF.
3. **Evidence Verification (`app/rag/citations.py`):** Post-generation lexical overlap check (`0.25` threshold) filters unsupported claims before returning citations.

---

## 6. Local Ollama & QLoRA Fine-Tuning (Experimental)

MaintiDoc AI uses **Ollama exclusively** for LLM inference (`OLLAMA_MODEL=qwen2.5:3b`).

An experimental **QLoRA 4-bit NF4** fine-tuning pipeline (`r=16`, `alpha=32`, `Qwen/Qwen2.5-3B-Instruct`, `105` ChatML training examples, `23` validation examples) was executed on a temporary GPU runtime and exported locally to Ollama as `qwen2.5:3b-maintidoc-ft`.

**Phase 15 Evaluation Summary (20 frozen `test` questions, `qwen2.5:3b` vs `qwen2.5:3b-maintidoc-ft`):**
- **Improvements:** Mean latency reduced by `23.9%` (`28.19 s` vs `37.04 s`) and Token F1 increased (`0.3581` vs `0.2832`).
- **Regressions / Mixed Results:** Lower qualitative accuracy (`12/20` correct for base vs `9/20` for fine-tuned) and occasional omissions/distortions due to the small single-manual training corpus (`SAN-MAN-001`, 9 pages).
- **Conclusion:** `qwen2.5:3b` remains the recommended default model, with `qwen2.5:3b-maintidoc-ft` kept as an experimental opt-in tag. See [docs/FINE_TUNING.md](docs/FINE_TUNING.md).

---

## 7. Security & Privacy

- **Zero external LLM calls:** All inference runs locally through Ollama.
- **Document RBAC:** SQL filtering (`access_groups && user_groups`) ensures unauthorized documents never enter the LLM context.
- **MCP Tool Governance:** `create_ticket` requires human approval (`interrupt()`), an HMAC-SHA256 token (TTL `300 s`), and SHA-256 idempotency tracking (`consumed_tokens`).
- **Secrets hygiene:** `.env` files, GGUF weights, raw manuals, and PostgreSQL volumes are excluded from Git via `.gitignore`.

---

## 8. Local Installation & Configuration

```powershell
# 1. Create virtual environment and install dependencies
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"

# 2. Configure environment variables from template
Copy-Item .env.example .env
# Edit .env with your PostgreSQL credentials and 32+ char secrets

# 3. Start PostgreSQL 16 + pgvector
docker compose up -d postgres

# 4. Pull local Ollama model
ollama pull qwen2.5:3b

# 5. Run the FastAPI application
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/`.

---

## 9. Docker Compose Deployment

```bash
# Build and start PostgreSQL + MaintiDoc API (CPU-only image ~2.56 GB)
docker compose --profile app up -d --build
```

- API binds strictly to `127.0.0.1:${API_PORT:-8000}:8000`.
- Ollama is reached on the host via `OLLAMA_BASE_URL=http://host.docker.internal:11434` with `OLLAMA_MODEL=qwen2.5:3b`.

---

## 10. Running Tests & Linting

```powershell
# Unit, agent, security, and MCP tests (excluding live PostgreSQL integration tests)
pytest -m "not integration" -q --tb=short

# Linting
ruff check app/ mcp_server/ tests/ eval/ scripts/ training/ --select E,F,W --ignore E501
```

---

## 11. FastAPI Endpoints & MCP Server

- **API Endpoints:** `GET /health`, `GET /ready`, `POST /api/login`, `POST /api/logout`, `GET /api/me`, `POST /api/ask`, `POST /api/approve`, `GET /api/documents/{doc_id}`, `GET /api/documents/{doc_id}/pdf`, `GET /api/images/{image_name}`, `POST /api/audio/transcribe`, `POST /api/feedback`, `GET /api/feedback/summary`, `GET /metrics`.
- **MCP Server (`mcp_server/server.py`):** Custom JSON-RPC 2.0 server over `stdio` exposing history lookup and HMAC-protected ticket creation.

---

## 12. Project Structure

```text
projet_MAINTiDOC/
├── app/                # FastAPI, LangGraph agent, RAG, audio ASR, auth, static UI
├── mcp_server/         # Custom JSON-RPC 2.0 stdio MCP server
├── db/                 # PostgreSQL schema & migrations
├── docs/               # Architecture, security, deployment & fine-tuning docs
├── eval/               # Retrieval & generation evaluation suite + gold_v2.jsonl
├── prompts/            # Versioned YAML prompts
├── scripts/            # Corpus ingestion & helper scripts
├── tests/              # Pytest unit, security, and MCP test suites
├── training/           # QLoRA scripts, Colab notebook & Ollama Modelfile
├── Dockerfile          # Multi-stage CPU-only runtime image
└── docker-compose.yml  # PostgreSQL + pgvector + MaintiDoc API
```

---

## 13. Known Limitations & Roadmap

- **Single-manual corpus:** Currently grounded on `SAN-MAN-001 v1.1` (9 pages); multi-equipment manuals are needed for broader coverage.
- **CPU inference latency:** Cold RAG queries take ~80–110 s and warm queries ~16–35 s on CPU-only hardware.
- **Experimental fine-tuning:** Mixed results on `Test20` (`qwen2.5:3b` remains default).
- **Roadmap:** Expand real industrial PDF corpus, enable VLM routing on GPU deployments, and re-evaluate QLoRA v3 on multi-equipment data.

---

## 14. License

This project is developed as an academic / PFE engineering project. Specify a license file before external redistribution.
