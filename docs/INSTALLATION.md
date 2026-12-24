# Guide d'Installation Locale

## Prérequis
- Python 3.11+ (`uv` recommandé)
- Docker & Docker Compose (PostgreSQL 16 + pgvector)
- Ollama (`qwen2.5:3b`, `qwen2.5vl:3b` pour CPU, ou `qwen2.5vl:7b` pour GPU)

## Étapes
```powershell
# 1. Installer les dépendances Python
uv sync --extra dev

# 2. Configurer l'environnement
Copy-Item .env.example .env

# 3. Démarrer PostgreSQL + pgvector
docker compose up -d postgres

# 4. Appliquer les migrations SQL
Get-ChildItem db/migrations/*.sql | Sort-Object Name | ForEach-Object {
    docker exec -i maintidoc-postgres psql -U maintidoc_user -d maintidoc < $_.FullName
}

# 5. Télécharger les modèles Ollama
ollama pull qwen2.5:3b
ollama pull qwen2.5vl:3b

# 6. Indexer le manuel SAN-MAN-001
.venv\Scripts\python.exe scripts/ingest_corpus.py

# 7. Lancer l'API FastAPI
.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
```
