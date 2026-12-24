# Phase 10 — Audit des Citations et Sources Documentaires Actuelles (`PHASE_10_CURRENT_CITATION_AUDIT.md`)

**Date de l'audit :** 2026-12-20  
**Périmètre inspecté :** `app/agent/state.py`, `app/agent/nodes.py`, `app/rag/store.py`, `app/main.py`, `app/core/auth.py`, `app/templates/index.html`, `db/migrations/001_initial_schema.sql`, `data/precomputed_demo.json`, `data/`, `legacy/`.

---

## 1. Structure actuelle des réponses et citations (`app/agent/state.py` & `nodes.py`)

- **Modèle `AgentOutput` (`app/agent/state.py` L56-69) :**
  - `status`: `"answered" | "needs_clarification" | "abstained"`
  - `answer`: `str`
  - `citations`: `list[CitationItem]`
  - `established_facts`, `visual_observations`, `unconfirmed_hypotheses`, `uncertainties`, `clarification_question`, `proposed_action`, `created_ticket`, `thread_id`, `metadata`.
- **Modèle `CitationItem` (`app/agent/state.py` L10-18) :**
  - Champs actuels : `evidence_id`, `document_id`, `version`, `page`, `element_id`, `provenance`.
  - **Lacune identifiée :** `CitationItem` ne transporte pas l'extrait exact (`excerpt`) ni le type/chemin visuel (`element_type`, `image_path`), alors que `EvidenceEntry.content` est déjà disponible dans `state.evidence_pool` lors de la reconstruction des citations dans `verify_evidence` (`app/agent/nodes.py` L641-648).

---

## 2. Stockage PostgreSQL et récupération des sources (`db/migrations/001_initial_schema.sql` & `app/rag/store.py`)

- **Tables :**
  - `documents` (`document_id`, `title`, `version`, `equipment_family`, `content_hash`, `access_groups TEXT[]`, `license`, `ingested_at`).
  - `text_chunks` (`id`, `document_id`, `page`, `element_id`, `element_type`, `content`, `embedding`, `metadata`).
  - `image_items` (`id`, `document_id`, `page`, `element_id`, `element_type`, `image_path`, `ocr_text`, `embedding`, `metadata`).
- **RBAC SQL existant :** `search_text_chunks`, `search_text_lexical`, `search_image_items` et `check_image_access` filtrent avec `access_groups && %s::text[]`.
- **Lacune identifiée :** Aucune méthode dédiée dans `PgVectorStore` pour récupérer les métadonnées d'un document (`document_id`) ou le détail d'une preuve (`element_id`, `page`) pour un `user_groups` donné.

---

## 3. Endpoints FastAPI & stockage des fichiers (`app/main.py`, `data/`, `legacy/`)

- **Endpoints existants :** `/health`, `/ready`, `/metrics`, `/api/login`, `/api/logout`, `/api/me`, `/api/ask`, `/api/approve`, `/api/telegram/webhook`, `/`, `/static/*`.
- **Lacune identifiée :** **Aucun endpoint** n'existe pour consulter un document PDF, ses métadonnées, un extrait précis ou une image technique extraite (`data/processed/images/`).
- **Stockage disque réel constaté :**
  - Images extraites : `data/processed/images/SAN-MAN-001_p01_image_01.png` à `SAN-MAN-001_p06_image_01.png`.
  - PDFs présents : `legacy/Manuel_Maintenance_SAN_Projet_Integrateur.pdf` (manuel source de `SAN-MAN-001`), `data/raw/compresseurs/COMP-SCREW-002.pdf`, `data/raw/pompes/PUMP-CENTRIF-001.pdf`.
  - **Exigence sécurité :** Les chemins internes sur disque ne doivent jamais être exposés dans l'API ; l'accès doit passer par un identifiant `document_id` / `image_name` validé + contrôle RBAC côté serveur.

---

## 4. Interface utilisateur actuelle (`app/templates/index.html`)

- Les citations sont affichées dans un tableau statique (`#sourcesBody`) à 4 colonnes non cliquables (`Document`, `Version`, `Page`, `Élément`).
- Aucun bouton « Sources utilisées (N) », aucune puce interactive sur la réponse, et aucune visionneuse PDF/image ou panneau latéral de consultation.

---

## 5. Authentification & autorisations (`app/core/auth.py`)

- Les routes `GET` authentifiées utilisent `_auth_user_read_dep` (`get_current_user(request, require_csrf=False)`), validant le cookie JWT HS256 ou le header `Authorization: Bearer <jwt>` (avec repli `demo_operator` `["techniciens_stockage"]` uniquement si `DEMO_MODE=True` et `ENVIRONMENT != "production"`).
- Tous les nouveaux endpoints de consultation devront impérativement réutiliser `Depends(_auth_user_read_dep)` et vérifier les groupes autorisés.
