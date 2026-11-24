# MaintiDoc — assistant de maintenance SAN

Assistant documentaire multimodal et agentique pour la maintenance de baies de stockage SAN.  
Projet de démonstration : un seul document technique (`SAN-MAN-001 v1.1`, 9 pages).

> **Aide documentaire, pas de diagnostic garanti.**
> MaintiDoc ne pilote aucun équipement. Seul un technicien habilité prend les décisions.

---

## Architecture

```mermaid
flowchart LR
    U["Technicien"] -->|question + image?| WEB["FastAPI\n127.0.0.1:8000"]
    WEB --> G["LangGraph\n9 nœuds"]
    G --> ACC["check_access\nRBAC"]
    ACC --> RG["risk_gate\ndéterministe"]
    RG --> ANA["analyze_request\nVLM si image"]
    ANA --> RET["retrieve\nhybride RRF 3 canaux"]
    RET --> HIST["consult_history\nMCP stdio"]
    HIST --> BA["build_answer\nLLM JSON"]
    BA --> VE["verify_evidence\ncitations vérifiées"]
    VE --> HA["human_approval\ninterrupt()"]
    HA --> DEC["decide\nsortie structurée"]

    RET -.->|"dense BGE-M3\nlexical FTS\nvisuel CLIP"| PG["PostgreSQL\npgvector"]
    HIST -.->|stdio| MCP["MCP Server\ntickets"]
```

### Composants principaux

| Couche | Fichiers | Rôle |
|--------|----------|------|
| RAG | `app/rag/` | Ingestion PDF, embeddings BGE-M3 + CLIP, recherche hybride RRF, store pgvector |
| Agent | `app/agent/` | Graphe LangGraph, nœuds, sécurité pré/post, état typé, LLM Ollama |
| MCP | `mcp_server/` | Serveur JSON-RPC stdio, tickets séquentiels, HMAC, idempotence |
| Web | `app/main.py`, `app/templates/`, `app/static/` | FastAPI, UI sobre, modes mock et pré-calculé |
| Tests | `tests/` | 47 tests unitaires (agent, sécurité MCP, citations) |

---

## Installation

```powershell
# 1. Cloner et entrer dans le projet
cd projet_MAINTiDOC

# 2. Environnement Python
uv sync

# 3. Base de données (PostgreSQL 16 + pgvector)
docker compose up -d
# Appliquer les migrations
Get-ChildItem db/migrations/*.sql | Sort-Object Name | ForEach-Object {
    psql -U maintidoc -d maintidoc -f $_.FullName
}

# 4. Modèles Ollama
ollama pull qwen2.5:3b
ollama pull qwen2.5vl:3b

# 5. Copier et adapter le fichier de configuration
Copy-Item .env.example .env

# 6. Ingestion du document
.venv/Scripts/python.exe scripts/ingest_corpus.py

# 7. Lancer le serveur
.venv/Scripts/uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
```

Ouvrir http://127.0.0.1:8000 dans le navigateur.

---

## Utilisation en ligne de commande

```powershell
# Question texte
.venv/Scripts/python.exe scripts/ask.py "Quel est le sens de AL-01 ?"

# Question avec image
.venv/Scripts/python.exe scripts/ask.py "Le voyant orange permet-il un diagnostic certain ?" --image data/processed/images/SAN-MAN-001_p05_image_01.png

# Demande de ticket (déclenche l'approbation humaine)
.venv/Scripts/python.exe scripts/ask.py "Préparer un ticket d'intervention pour le disque B03"
```

---

## Tests et vérification

```powershell
.venv/Scripts/pytest.exe -v
.venv/Scripts/ruff.exe check .
```

Ou via le script de vérification complète :

```powershell
powershell -File scripts/check_all.ps1
```

---

## Limites

Voir [`docs/limites.md`](docs/limites.md) pour la liste complète.
