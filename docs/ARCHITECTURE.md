# Architecture MaintiDoc

MaintiDoc est un assistant documentaire multimodal et agentique pour la maintenance industrielle (`SAN-MAN-001 v1.1`, équipement `SAN-LAB-2000`).

```mermaid
flowchart LR
    U["Technicien / Telegram"] -->|HTTPS / Webhook| API["FastAPI\napp/main.py"]
    API --> AUTH["JWT HS256 + CSRF\napp/core/auth.py"]
    AUTH --> GRAPH["LangGraph\napp/agent/graph.py"]
    GRAPH --> RG["risk_gate\ndéterministe"]
    RG --> ANA["analyze_request\nQwen2.5-VL si image"]
    ANA --> RET["retrieve\nRRF 3 canaux"]
    RET --> HIST["consult_history\nMCP stdio"]
    HIST --> BA["build_answer\nQwen2.5 JSON"]
    BA --> VE["verify_evidence\ncitations vérifiées"]
    VE --> HA["human_approval\ninterrupt()"]
    HA --> DEC["decide"]
    RET -.-> PG[("PostgreSQL 16 + pgvector")]
    HIST -.-> MCP["MCP Server\nmcp_server/server.py"]
```

## Composants principaux
- **API & Web (`app/main.py`)** : FastAPI, authentification JWT/CSRF, endpoints `/api/login`, `/api/logout`, `/api/me`, `/api/ask`, `/api/approve`, `/api/telegram/webhook`, `/health`, `/ready`, `/metrics`.
- **Sécurité & Gouvernance (`app/core/`)** : `config.py` (pydantic-settings), `auth.py` (PBKDF2 + JWT HS256 + rate limit login), `audit.py` (logs JSONL pseudonymisés), `uploads.py` (validation magic bytes & anti-path-traversal), `observability.py` (LangSmith optionnel + métriques Prometheus).
- **RAG (`app/rag/`)** : `ingest.py` (PyMuPDF + OCR fallback), `embeddings.py` (BGE-M3 1024-d, CLIP ViT-B/32 512-d), `search.py` (dense + FTS + CLIP + RRF), `reranker.py` (BGE-Reranker-v2-m3 optionnel), `citations.py`, `store.py` (PostgreSQL + pgvector).
- **Agent (`app/agent/`)** : `graph.py`, `nodes.py`, `safety.py`, `llm.py`, `state.py`, `tools.py`.
- **Serveur MCP (`mcp_server/`)** : JSON-RPC 2.0 sur `stdio`, RBAC, jetons HMAC-SHA256 TTL 300 s, idempotence (`consumed_tokens`).
