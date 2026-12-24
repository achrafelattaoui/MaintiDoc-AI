# Phase 12.2 — Rapport de Construction de l'Image Docker (`PHASE_12_2_DOCKER_BUILD_REPORT.md`)

**Date :** 2026-12-22  
**Image construite :** `maintidoc-ai:phase12.2`  
**Taille de l'image :** `10.9 GB` *(inclut PyTorch + bibliothèques CUDA/CPU tirées par `sentence-transformers` et `faster-whisper`)*

---

## 1. Anomalie détectée et corrigée lors du build

- **Erreur rencontrée au premier essai (`task-4999`) :** `hatchling` a échoué lors de `pip install --prefix=/install .` avec `OSError: Readme file does not exist: README.md` car `pyproject.toml` déclare `readme = "README.md"` et `packages = ["app"]`.
- **Correction minimale appliquée dans [Dockerfile](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/Dockerfile#L17-L19) :**
  - Ajout de `README.md` et `COPY app/ ./app/` dans le stage `builder` avant `pip install --prefix=/install .`.
- **Résultat après correction (`task-5008`) :** Build multi-stage complet réussi (`exit code 0`), toutes les couches `builder` et `runtime` générées et taguées `maintidoc-ai:phase12.2`.

---

## 2. Vérifications de contenu & hygiène de l'image

- **Dépendances installées :** `fastapi`, `uvicorn`, `pydantic`, `psycopg-binary`, `pgvector`, `sentence-transformers`, `langgraph`, `pymupdf`, `faster-whisper==1.2.1`, `ctranslate2==4.9.4`, `av==18.1.1`, `python-multipart==0.0.37`.
- **Fichiers embarqués :** `/app/app/`, `/app/mcp_server/`, `/app/prompts/`, `/app/db/`, `/app/scripts/`, `/app/data/raw/san/SAN-MAN-001.pdf`, `/app/data/processed/images/`.
- **Exclusions vérifiées :** aucun `.env`, aucun secret, aucun dossier `legacy/` ni `.venv/` dans l'image finale.
- **Note d'optimisation future :** installer `torch` CPU-only (`--index-url https://download.pytorch.org/whl/cpu`) réduirait fortement la taille de l'image (`< 3 GB` au lieu de `10.9 GB`).
