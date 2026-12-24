# Phase 12.2D — Rapport de Validation Fonctionnelle et Runtime sous Docker (`PHASE_12_2_DOCKER_RUNTIME_VALIDATION_REPORT.md`)

**Date :** 2026-12-22  
**Verdict final :** **`VALIDATED WITH CONDITIONS`**

---

## 1. Environnement Docker & Configuration utilisée

- **Image :** `maintidoc-ai:phase12.2` (`10.9 GB`), utilisateur non-root `maintidoc` (`uid=10001`, `gid=10001`).
- **Conteneur de validation :** `maintidoc-api-phase12-2d-rag` (binding `127.0.0.1:8015->8000/tcp`, arrêté après validation ; aucune modification/suppression des conteneurs, images, réseaux ou volumes existants).
- **Connexion PostgreSQL :** `maintidoc-postgres` (`pgvector/pgvector:0.8.0-pg16`, volume persistant `maintidoc_pgvector_data`) joint depuis le conteneur via `--add-host=host.docker.internal:host-gateway`, `POSTGRES_HOST=host.docker.internal`, `POSTGRES_PORT=5433`.
- **Ollama hôte :** `OLLAMA_BASE_URL=http://host.docker.internal:11434`, `OLLAMA_MODEL=qwen2.5:3b`, `PROFILE=CPU_DEMO`.
- **Cache HuggingFace :** montage en lecture seule `-v C:\Users\USER\.cache\huggingface:/home/maintidoc/.cache/huggingface:ro` (contenant `BAAI/bge-m3`, `sentence-transformers/clip-ViT-B-32`, `Systran/faster-whisper-small`).
- **Logs :** volume dédié `maintidoc_logs_phase12_2d:/app/logs`.
- **Services préservés :** `8014` (API locale), `5432` (`fraudlens-postgres`), `8000` (`fraudlens-api`), `5433` (`maintidoc-postgres`).

---

## 2. Résultats des tests API & Santé (Phase C)

| Test | Statut | Preuve observée |
| :--- | :---: | :--- |
| `GET /health` | **PASS** | `200 {"status": "ok", "service": "maintidoc", "version": "0.1.0"}` |
| `GET /ready` | **PASS** | `200 {"status": "ready", "postgres": "connected"}` |
| `GET /api/documents/SAN-MAN-001` | **PASS** | `200`, `pdf_available: true` |
| `GET /api/documents/SAN-MAN-001/pdf?page=5` | **PASS** | `200`, signature `%PDF-` vérifiée |
| `GET /api/images/SAN-MAN-001_p01..p06_image_01.png` | **PASS** | **6/6** images extraites retournent HTTP `200` |
| Permissions écriture `/app/logs` | **PASS** | Création/suppression fichier test réussie sous UID `10001` |
| Connectivité Ollama depuis le conteneur | **PASS** | `curl -fsS http://host.docker.internal:11434/api/tags` -> `0` |

---

## 3. Résultats du chargement des modèles et du RAG réel (Phase D)

- **`BGE-M3` & `CLIP ViT-B/32` :** chargés avec succès depuis le cache HuggingFace monté.
- **`Faster-Whisper` (`small`, INT8 CPU, `local_files_only=True`) :** chargé avec succès (`FASTER_WHISPER_OK`).
- **Requête RAG réelle (`POST /api/ask`, `use_mock=false`, `use_precomputed=false`) :**
  - Question : `"Quel est le sens de AL-01 ?"` (`user_groups: ["techniciens_stockage"]`)
  - Durée totale (avec chargement initial des modèles sur CPU) : **`96,33 s`**
  - Statut : **`answered`**, modèle : **`qwen2.5:3b`**
  - Réponse : *"Le code AL-01 indique que le chemin de la file de charge (FC) est dégradé, et il est recommandé de vérifier DIAG-FC-01 et FIG-02 pour plus d'informations."*
  - Citations vérifiées : **`E1`** (`page_05_text`, p.5), **`E2`** (`p05_table_01`, p.5), **`E3`** (`p05_table_01_row_01`, p.5).
  - Nœuds traversés : `check_access -> risk_gate -> analyze_request -> retrieve -> consult_history -> build_answer -> verify_evidence -> human_approval -> decide`.

---

## 4. Sécurité, Logs & Persistance (Phase E)

- Exécution non-root vérifiée (`uid=10001(maintidoc) gid=10001(maintidoc)`), pas d'exposition `0.0.0.0` côté hôte (`127.0.0.1:8015`).
- `/app/logs/security_audit.jsonl` écrit avec `user_pseudo` pseudonymisé, sans secrets ni texte brut de question.
- Données `maintidoc-postgres` intactes après tests : `documents=1`, `text_chunks=59`, `image_items=6`.

---

## 5. Anomalies / Conditions identifiées & Recommandations

1. **Variable `OLLAMA_MODEL` par défaut (`qwen2.5:7b` vs `qwen2.5:3b`) :** sans `-e OLLAMA_MODEL=qwen2.5:3b`, l'API dans le conteneur lève `RuntimeError: Ollama model 'qwen2.5:7b' is not installed`. *Recommandation :* transmettre explicitement `OLLAMA_MODEL` dans `docker-compose.yml`.
2. **Cache HuggingFace hors image :** l'image `maintidoc-ai:phase12.2` n'embarque pas les poids HuggingFace ; le fonctionnement hors-ligne complet du RAG/ASR nécessite de monter le volume `/home/maintidoc/.cache/huggingface`.
3. **Note d'architecture future :** l'optimisation PyTorch CPU-only (`< 3 GB` au lieu de `10.9 GB`) reste à traiter dans une phase dédiée ultérieure.
