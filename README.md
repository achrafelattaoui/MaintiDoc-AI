# MaintiDoc

Assistant documentaire multimodal et agentique pour la maintenance industrielle (Storage Area Network - SAN).

> [!IMPORTANT]
> **Avertissement de Sécurité & Responsabilité Opérationnelle :**
> MaintiDoc est strictement un système d'aide à la consultation documentaire et à la préparation administrative.
> - Il ne pilote, n'actionne et ne télécommande aucun équipement physique ni baie de stockage (aucun accès direct aux interfaces de gestion ou contrôleurs).
> - Il ne garantit en aucun cas l'exactitude des diagnostics ni la complétude des procédures de dépannage proposées.
> - Il ne remplace ni les procédures constructeurs officielles, ni les habilitations professionnelles, ni les protocoles de sécurité.
> - Seul un technicien humain qualifié et habilité est responsable des décisions et des interventions sur site.

---

## Architecture de Recherche et Stockage (Étapes A & B)

Le moteur de recherche MaintiDoc repose sur **PostgreSQL 16 + pgvector 0.8.0** avec une architecture hybride à 3 canaux :

1. **Stockage & Dénormalisation RBAC (`db/migrations/`)** :
   - `documents` : Registre des manuels avec empreinte `content_hash` et étiquettes d'accès GIN.
   - `text_chunks` : Chunks de texte et tableaux avec embeddings denses BGE-M3 (dim 1024, index HNSW cosine), colonnes générées `tsv_fr` (dictionnaire français) et `tsv_simple` (verbatim pour acronymes WWPN, MPIO, LUN) avec index GIN, et `access_groups` dénormalisé pour pré-filtrage direct sans jointure.
   - `image_items` : Schémas et figures (sauvegardés sur disque dans `data/processed/images/`) avec embeddings CLIP ViT-B/32 (dim 512, index HNSW cosine), filtrage des images décoratives (`element_type = 'decorative'`), et `access_groups` dénormalisé.
   - Paramètre `hnsw.iterative_scan = 'relaxed_order'` activé pour préserver le rappel lors du filtrage HNSW.

2. **Recherche Hybride 3 Canaux & Fusion RRF (`app/rag/search.py`)** :
   - Canal 1 : Dense sémantique (BGE-M3).
   - Canal 2 : Lexical plein texte (PostgreSQL FTS avec `ts_rank_cd` pondéré français + simple).
   - Canal 3 : Visuel (CLIP ViT-B/32 sur les schémas techniques).
   - Fusion RRF multi-canaux pondérée ($\text{RRF}(e) = \sum w_c / (k + \text{rank}_c)$) au niveau page et chunk.

3. **Reranker Cross-Encoder Multilingue (`app/rag/reranker.py`)** :
   - Modèle cible : `BAAI/bge-reranker-v2-m3` derrière l'interface `RerankerProtocol`.
   - `MockReranker` déterministe pour tests unitaires rapides hors ligne.
   - Aucun repli silencieux en évaluation/production : si BGE ne charge pas, une exception explicite est levée.

4. **Validation des Citations (`app/rag/citations.py`)** :
   - Vérifie qu'une référence `(document_id, version, page, element_id)` :
     - A réellement été récupérée dans le contexte de la session.
     - Respecte l'habilitation RBAC de l'utilisateur.
     - Soutient lexicalement et sémantiquement l'affirmation associée (`LexicalOverlapEvaluator`, avec point d'extension `LLMCitationVerifier`).

---

## Prérequis

- **Python** : Version 3.11 (`>=3.11,<3.13`).
- **Gestionnaire d'environnement** : [`uv`](https://docs.astral.sh/uv/) (v0.5+).
- **Conteneurisation** : Docker et Docker Compose.

---

## Guide de Démarrage Rapide

### 1. Configuration de l'environnement

```bash
# Copier le fichier d'exemple (identifiants factices CHANGE_ME)
cp .env.example .env

# Installer les dépendances figées
uv sync --all-extras
```

### 2. Démarrage de PostgreSQL avec pgvector

```bash
# Démarrer le conteneur PostgreSQL 16 (image pgvector/pgvector:0.8.0-pg16)
docker compose up -d

# Vérifier l'état de santé du conteneur (doit être healthy sur 127.0.0.1:5432)
docker compose ps
```

### 3. Ingestion du corpus documentaire (Idempotente)

```bash
# Ingestion du manuel SAN (applique les migrations 001 à 004 et vérifie les modèles réels)
uv run python scripts/ingest_corpus.py

# Ré-ingestion forcée (par exemple lors d'un changement de modèle ou de révision) :
uv run python scripts/ingest_corpus.py --force

# Relancer pour vérifier l'idempotence :
uv run python scripts/ingest_corpus.py
# -> Affiche : Processing document 'SAN-MAN-001': (status: UNCHANGED). No re-ingestion needed.
```

### 4. Rapport de comparaison avec le prototype legacy

```bash
uv run python scripts/compare_with_legacy.py
# Résultat : 10/10 Concordance Top-1 (100.0%), Recouvrement Jaccard moyen = 1.00
```

### 5. Évaluation de Recherche d'Information (IR Benchmark)

Le script `eval/run_retrieval_eval.py` compare les 4 configurations :
1. `dense_only` (BGE-M3 seul)
2. `hybrid` (BGE-M3 + FTS PostgreSQL + CLIP)
3. `hybrid_reranked` (BGE-M3 + FTS + CLIP + BGE-Reranker-v2-m3)
4. `legacy` (Prototype NumPy/LlamaIndex)

```bash
# Exécution de l'évaluation (refuse de tourner si gold.jsonl n'est pas annoté) :
uv run python eval/run_retrieval_eval.py --gold eval/gold.jsonl
```

> [!NOTE]
> **Politique d'évaluation & Données de référence :**
> - Le fichier `eval/gold.jsonl` contient le gabarit des 10 questions de référence avec champs `expected_pages` et `expected_elements` vides.
> - `run_retrieval_eval.py` **refuse strictement** de s'exécuter si des questions ne sont pas annotées par un humain et indique le nombre de questions manquantes. Aucune annotation n'est inventée automatiquement.

> [!WARNING]
> **Limites Méthodologiques :**
> - Le corpus actuel est restreint à 1 document technique SAN (`SAN-MAN-001`, 18 chunks textuels, 5 schémas techniques).
> - Les métriques (Recall@5, nDCG@5, MRR@10) sont **indicatives** et destinées à comparer le comportement relatif des configurations à iso-périmètre.

### 6. Exécution des tests automatisés

```bash
# Tests unitaires purs (sans dépendance à Docker, avec MockReranker et Embedders)
uv run pytest -m "not integration"

# Suite complète incluant les tests d'intégration en direct (RBAC dense et lexical)
uv run pytest

# Linter et formatage du code
uv run ruff check .
```

### 7. Interface Streamlit

```bash
# Lancement de l'interface Streamlit (connectée à PostgreSQL + pgvector)
uv run streamlit run legacy/app.py
```
