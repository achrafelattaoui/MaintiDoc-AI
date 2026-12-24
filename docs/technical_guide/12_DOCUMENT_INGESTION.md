# 12 — Ingestion Documentaire Multimodale (PDF, Tableaux, Images, OCR)

## A. Objectif de cette partie
Transformer les manuels techniques industriels PDF (texte, tableaux structurés, schémas et figures) en chunks textuels et visuels indexés dans PostgreSQL/pgvector, avec déduplication par empreinte SHA-256 et traçabilité exacte des numéros de page et identifiants de figures.

## B. Fonctionnement détaillé
1. **Extraction PDF** (`DocumentExtractor@L55` dans `app/rag/ingest.py`) :
   - `extract_document@L63` parcourt les pages du PDF, extrait les paragraphes, nettoie les cellules de tableaux (`clean_table_cell@L27`), détecte les identifiants de figures (`_detect_figure_id@L315`) et tente un OCR (`_attempt_ocr@L322`) si nécessaire.
2. **Empreinte & Reproductibilité** :
   - `compute_sha256@L50` identifie le contenu exact du fichier source.
   - `compute_ingest_config_hash@L41` trace les paramètres de chunking/modèles pour détecter si une ré-ingestion est nécessaire.
3. **Vectorisation & Stockage** (`scripts/ingest_corpus.py`) :
   - `ingest_document@L68` orchestre l'extraction, génère les embeddings texte **BGE-M3 (1024D)** et les embeddings image **CLIP ViT-B/32 (512D)**, puis insère le tout dans `documents`, `text_chunks` et `image_items`.
   - `load_legacy_precomputed_embeddings@L24` permet d'importer des embeddings précalculés si disponibles.
4. **Validation du corpus** (`scripts/check_corpus.py`) :
   - `validate_corpus@L38` vérifie la présence, l'intégrité et l'exploitabilité des PDF du corpus avant ingestion.

État réel observé dans PostgreSQL : **1 document** (`SAN-MAN-001`), **59 `text_chunks`**, **6 `image_items`**.

## C. Étapes d'exécution d'une ingestion
1. Vérifier les PDF disponibles via `python scripts/check_corpus.py`.
2. Lancer `python scripts/ingest_corpus.py`.
3. `DocumentExtractor.extract_document` extrait texte, lignes de tableaux (`table_row`) et images sur disque.
4. Les embeddings BGE-M3 et CLIP sont calculés localement.
5. Les données, vecteurs et `access_groups` RBAC sont enregistrés en transaction PostgreSQL.

## D. Dossiers et fichiers impliqués
| Fichier | Rôle |
|---|---|
| `app/rag/ingest.py` | Extracteur PDF multimodal (`DocumentExtractor`), nettoyage tableaux, OCR, hashes |
| `scripts/ingest_corpus.py` | Pipeline CLI d'ingestion complète vers PostgreSQL/pgvector |
| `scripts/check_corpus.py` | Audit et validation des fichiers PDF du corpus |
| `app/rag/store.py` | Persistence des documents, chunks et images en base |
| `data/` | Répertoire des manuels PDF (ex. `SAN-MAN-001.pdf`) et images extraites |
| `db/migrations/001_initial_schema.sql` | Schéma initial d'ingestion |
| `db/migrations/005_allow_table_row_element_type.sql` | Support explicite du type `table_row` |

## E. Classes et fonctions importantes
- `app/rag/ingest.py` : `clean_table_cell@L27`, `compute_ingest_config_hash@L41`, `compute_sha256@L50`, `DocumentExtractor@L55` (`extract_document@L63`, `_detect_figure_id@L315`, `_attempt_ocr@L322`).
- `scripts/ingest_corpus.py` : `load_legacy_precomputed_embeddings@L24`, `ingest_document@L68`, `main@L208`.
- `scripts/check_corpus.py` : `validate_corpus@L38`, `main@L146`.

## F. Relations entre fichiers et communications
- `scripts/ingest_corpus.py` instancie `DocumentExtractor` (`app/rag/ingest.py`), utilise les modèles BGE-M3 / CLIP et écrit via `app/rag/store.py` dans PostgreSQL.
- `app/main.py` sert ensuite les PDF et images extraits aux utilisateurs authentifiés (avec vérification RBAC) via `_DOCUMENT_REGISTRY` et les routes `/api/documents/...`.

## G. Technologies utilisées
- **Extraction PDF** (PyMuPDF / pdfplumber selon implémentation dans `ingest.py`).
- **OCR** (`_attempt_ocr` pour images/scans).
- **BGE-M3** (embeddings texte multilingues 1024D).
- **CLIP ViT-B/32** (embeddings images 512D).
- **PostgreSQL + pgvector**.

## H. Tests qui valident cette partie
- Tests unitaires d'extraction et de chunking dans `tests/` (`203 passed` sur `pytest -m "not integration"`).
- Données réellement ingérées et vérifiées en base : `SAN-MAN-001` (59 chunks texte, 6 images).

## I. Questions probables du professeur (Soutenance)
1. **Comment gérez-vous les tableaux techniques dans les manuels PDF ?**
   `clean_table_cell` normalise les cellules et les stocke avec le type `table_row` (autorisé par la migration `005`) pour préserver la structure clé-valeur des codes d'alarme ou spécifications.
2. **Comment les schémas et figures d'un manuel sont-ils retrouvés lors d'une question ?**
   Les images sont extraites, associées à un identifiant détecté (`_detect_figure_id`) et indexées vectoriellement avec CLIP ViT-B/32 dans `image_items`.
3. **À quoi sert `compute_sha256` lors de l'ingestion ?**
   À détecter si un document a déjà été ingéré à l'identique et éviter les doublons ou ré-ingestions inutiles.
4. **Pourquoi calculer aussi un `compute_ingest_config_hash` ?**
   Si l'on change de modèle d'embedding ou de stratégie de découpage, ce hash permet d'identifier les documents à ré-indexer.
5. **Que fait `check_corpus.py` ?**
   Il vérifie que les PDF présents sont lisibles, non vides et ne sont pas de simples fichiers placeholders avant de lancer une ingestion coûteuse.
6. **Combien de chunks et d'images sont actuellement indexés pour `SAN-MAN-001` ?**
   59 chunks textuels et 6 images dans PostgreSQL.
7. **Comment les droits d'accès RBAC sont-ils associés aux documents ingérés ?**
   Lors de l'ingestion, chaque document et ses chunks reçoivent leurs `access_groups`, dénormalisés dans `text_chunks` pour un filtrage direct.
8. **Que se passe-t-il si une page PDF contient du texte sous forme d'image scannée ?**
   `_attempt_ocr` est prévu pour tenter une reconnaissance optique de caractères sur le contenu visuel.
9. **Où sont stockées les images extraites pour l'affichage dans l'interface web ?**
   Sur le disque dans le répertoire de données monté dans Docker, servies ensuite par FastAPI après contrôle RBAC.
10. **L'ingestion nécessite-t-elle un accès Internet ?**
    Non, une fois BGE-M3 et CLIP présents dans le cache local Hugging Face, toute l'ingestion est 100 % locale.
