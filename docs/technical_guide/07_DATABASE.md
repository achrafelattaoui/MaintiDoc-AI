# 07 — Base de données PostgreSQL & pgvector

## A. Objectif de cette partie
Assurer la persistance relationnelle (utilisateurs, sessions, tickets, approbations, retours qualité) et la recherche vectorielle + lexicale (chunks textuels BGE-M3 1024D, images CLIP 512D, index GIN `tsvector`) dans une base unique **PostgreSQL 16 + pgvector**.

## B. Fonctionnement détaillé
1. **Schéma évolutif par migrations SQL additives** (`db/migrations/001` à `008`), suivi par la table `schema_migrations`.
2. **Stockage multimodal** :
   - `documents` : métadonnées documentaires (`doc_id`, chemin, titre, hash SHA-256, `ingest_config_hash`).
   - `text_chunks` : texte extrait, page, type d'élément (`paragraph`, `table_row`, etc.), `access_groups` dénormalisés pour le RBAC, vecteur `embedding` (BGE-M3, 1024 dimensions), et colonne `tsv` / index GIN pour le BM25/FTS.
   - `image_items` : figures/schémas extraits, chemin image, caption/OCR, vecteur `embedding` (CLIP ViT-B/32, 512 dimensions).
3. **Sécurité & Gouvernance** :
   - `users` et `sessions` (migration `008`) pour l'authentification persistante, révocation via `jti` et expiration.
   - `tickets` et `approvals` (migration `006`) pour le workflow MCP Human-in-the-Loop.
   - `user_feedback` (migration `007`) pour l'évaluation continue et le tableau de bord responsables.

État observé en base (live) : **9 tables** (`documents`: 1, `text_chunks`: 59, `image_items`: 6, `users`: 3, `sessions`: 10, `user_feedback`: 0, `tickets`: 4, `approvals`: 0, `schema_migrations`) et **38 index**.

## C. Étapes d'exécution (cycle de vie)
1. Démarrage du conteneur `postgres` (`pgvector/pgvector:pg16`, volume persistant `maintidoc_pgvector_data`).
2. Healthcheck `pg_isready`.
3. Au démarrage de l'API FastAPI (`lifespan`), vérification de connexion et synchronisation des comptes (`sync_users_to_db` via `PostgresAuthStore.ensure_tables_ready` et `seed_accounts`).
4. À chaque requête RAG : filtrage RBAC sur `access_groups` + recherche hybride (cosinus `<=>` sur `vector` + `ts_rank_cd` sur FTS) + fusion RRF.

## D. Dossiers et fichiers impliqués
| Fichier | Rôle |
|---|---|
| `db/migrations/001_initial_schema.sql` | Tables `documents`, `text_chunks`, `image_items` + extension `vector` |
| `db/migrations/002_denormalize_access_groups.sql` | Ajout/dénormalisation `access_groups` sur les chunks pour filtrage RBAC rapide |
| `db/migrations/003_hybrid_search.sql` | Support recherche lexicale FTS (`tsvector`, index GIN) |
| `db/migrations/004_track_embedding_models.sql` | Traçabilité des modèles d'embeddings utilisés |
| `db/migrations/005_allow_table_row_element_type.sql` | Contrainte élargie pour `table_row` dans `text_chunks` |
| `db/migrations/006_mcp_tickets_and_approvals.sql` | Tables `tickets` et `approvals` (MCP HITL) |
| `db/migrations/007_user_feedback.sql` | Table `user_feedback` (notes, commentaires, citations) |
| `db/migrations/008_web_auth_users_sessions.sql` | Tables `users` et `sessions` (auth web persistante) |
| `app/rag/store.py` | Couche d'accès PostgreSQL pour le RAG |
| `app/core/auth_store.py` | Couche d'accès PostgreSQL pour l'authentification (`PostgresAuthStore`) |
| `scripts/backup_postgres.ps1` | Sauvegarde `pg_dump` horodatée |
| `scripts/restore_postgres.ps1` | Restauration contrôlée d'un dump |

## E. Classes et fonctions importantes
- `app/core/auth_store.py` : `PostgresAuthStore` (`__init__@L42`, `_connect@L45`, `ensure_tables_ready@L52`, `seed_accounts@L72`, `get_user_by_identifier@L105`, `record_session@L123`, `validate_session@L160`, `revoke_session@L186`), `_resolve_role_and_groups@L20`.
- `app/rag/store.py` : gestion des connexions et requêtes hybrides (signature complète : `NON VÉRIFIÉ` au-delà de L60 dans cette passe, voir `app/rag/store.py`).
- `mcp_server/server.py` : `get_db_connection@L54`, `_get_equipment_history@L262`, `_get_open_tickets@L301`, `_create_ticket@L337`.

## F. Relations entre fichiers et communications
- `docker-compose.yml` expose PostgreSQL sur `127.0.0.1:5433->5432` (protège le port `5432` utilisé par un autre projet sur l'hôte).
- `api` (conteneur) communique avec `postgres:5432` via le réseau Docker interne ; en exécution locale Uvicorn, `POSTGRES_PORT=5433` pointe vers `127.0.0.1:5433`.
- `app/core/auth.py` délègue la persistance à `PostgresAuthStore` (`app/core/auth_store.py`).

## G. Technologies utilisées
- **PostgreSQL 16** (`pgvector/pgvector:pg16`).
- **pgvector** (stockage et similarité cosinus pour vecteurs 1024D et 512D).
- **Full-Text Search PostgreSQL** (`tsvector` + index GIN).
- **psycopg** / driver PostgreSQL Python.

## H. Tests qui valident cette partie
- `tests/` (suite unitaire/mockée `pytest -m "not integration"` : 203 passed, 0 failed, 0 skipped au 2026-12-24).
- Vérification live : endpoint `GET /ready` vérifiant la connectivité PostgreSQL et l'état du store.

## I. Questions probables du professeur (Soutenance)
1. **Pourquoi utiliser pgvector dans PostgreSQL plutôt qu'une base vectorielle dédiée (Pinecone, Qdrant, Milvus) ?**
   Pour garantir la cohérence transactionnelle ACID entre les données relationnelles (RBAC, sessions, tickets, feedbacks) et les vecteurs, tout en simplifiant l'infrastructure Docker à un seul moteur de base de données.
2. **Pourquoi avoir dénormalisé `access_groups` dans la migration `002` ?**
   Pour éviter des jointures coûteuses lors de la recherche vectorielle : PostgreSQL peut filtrer les droits RBAC directement sur `text_chunks` avant ou pendant l'évaluation de similarité.
3. **Quelle est la dimension des vecteurs stockés ?**
   1024 dimensions pour le texte (BGE-M3) et 512 dimensions pour les images (CLIP ViT-B/32).
4. **Comment est réalisée la recherche hybride au niveau SQL ?**
   Elle combine la distance vectorielle pgvector et le score lexical Full-Text Search (`tsvector` indexé en GIN), puis fusionne les classements par RRF (Reciprocal Rank Fusion).
5. **Pourquoi PostgreSQL écoute-t-il sur le port `5433` côté hôte Windows ?**
   Pour éviter tout conflit avec le port `5432` déjà occupé sur la machine hôte, tout en conservant `5432` sur le réseau interne Docker.
6. **Comment les migrations sont-elles suivies ?**
   Par des scripts SQL numérotés (`001` à `008`) dans `db/migrations/` et une table `schema_migrations`.
7. **Que contient la table `sessions` (migration `008`) ?**
   L'identifiant de session, `user_id`, le `jti` du JWT pour permettre la révocation immédiate au logout, la date d'expiration et l'état de révocation.
8. **Comment évite-t-on l'écrasement des comptes existants au démarrage ?**
   `PostgresAuthStore.seed_accounts` insère/synchronise de manière contrôlée sans réinitialiser ni supprimer les comptes existants.
9. **Où sont stockés les tickets créés par l'agent MCP ?**
   Dans les tables `tickets` et `approvals` (migration `006`), avec traçabilité de l'approbation humaine.
10. **Comment sauvegarder et restaurer la base ?**
    Via les scripts PowerShell `scripts/backup_postgres.ps1` et `scripts/restore_postgres.ps1` tout en préservant le volume Docker `maintidoc_pgvector_data`.
