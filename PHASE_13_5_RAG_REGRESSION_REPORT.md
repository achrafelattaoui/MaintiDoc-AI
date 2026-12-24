# PHASE 13.5 — Rapport de Non-Régression RAG, Documents et Modèles

**Date :** 2026-12-22  
**Image testée :** `maintidoc-ai:phase13.5` (`b8a01fe71317`, port test `127.0.0.1:8015`)

## 1. Tests Documents & Images (F2)

| Test | Résultat | Preuve |
|---|---|---|
| `GET /api/documents/SAN-MAN-001` | **PASS** | `pdf_available: True` |
| `GET /api/documents/SAN-MAN-001/pdf?page=5` | **PASS** | HTTP `200`, `4 941 688` octets |
| `GET /api/images/SAN-MAN-001_p01..p06_image_01.png` | **PASS** | **6/6** images retournent HTTP `200` |

## 2. Chargement des Modèles CPU-only (F3)

- **`torch 2.16.0+cpu`** : opérationnel sans CUDA/NVIDIA.
- **`BGE-M3` & `CLIP ViT-B/32`** : chargés depuis le cache Hugging Face monté en lecture seule (`local_files_only=True`).
- **`Faster-Whisper small` (INT8 CPU)** : chargé avec succès (`FASTER_WHISPER_OK WhisperModel`) via `local_files_only=True` ajouté dans `app/audio/asr.py`.

## 3. Requête RAG Réelle (F4)

- **Question :** `"Quel est le sens de AL-01 ?"` (`user_groups: ["techniciens_stockage"]`, `use_mock=false`, `use_precomputed=false`, Ollama `qwen2.5:3b`)
- **Exécution à froid :**
  - Durée : **`83,21 s`** (vs `96,33 s` en Phase 12.2D)
  - Statut : **`answered`**
  - Citations : **`3`**
  - Réponse : *"Le code AL-01 indique que le chemin de la file de contrôle (FC) est dégradé, et il est recommandé de vérifier DIAG-FC-01 et FIG-02 pour plus d'informations."*
- **Exécution à chaud :**
  - Durée : **`16,06 s`**
  - Statut : **`answered`**, Citations : **`2`**

## 4. Tests Automatisés & Qualité (F6)

- **`pytest -m "not integration" -q --tb=short`** (avec `POSTGRES_PORT=5999` isolé) : **150/150 tests réussis** (5 tests `integration` désélectionnés, 0 échec, `exit code 0`).
- **`ruff check app/ mcp_server/ tests/ eval/ scripts/ training/ --select E,F,W --ignore E501`** : **`All checks passed!`** (`exit code 0`).
