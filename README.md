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

## Architecture de Stockage Vectoriel (Étape A)

Le stockage local du prototype legacy a été industrialisé vers **PostgreSQL 16 + pgvector** :
- **Base relationnelle et vectorielle (`maintidoc`)** :
  - `documents` : Registre des manuels avec empreinte `content_hash` et étiquettes de contrôle d'accès GIN (`access_groups`).
  - `text_chunks` : Chunks de texte et tableaux avec embeddings denses BGE-M3 (dimension 1024) et index HNSW cosine.
  - `image_items` : Schémas et figures (sauvegardés sur disque dans `data/processed/images/`) avec embeddings CLIP ViT-B/32 (dimension 512) et index HNSW cosine.
- **Pré-filtrage RBAC strict en SQL** : Les requêtes vectorielles appliquent la clause `d.access_groups && %(user_groups)s` au niveau de la requête SQL avant le calcul de distance, garantissant une étanchéité totale.
- **Fusion RRF (Reciprocal Rank Fusion)** : Fusion au niveau des pages avec $k=60$ combinant les résultats textuels et visuels.
- **Traçabilité et provenance** : Chaque élément de preuve restitué contient sa référence formelle `(document_id, version, page, element_id)`.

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
# Démarrer le conteneur PostgreSQL 16 (image épinglée pgvector/pgvector:0.7.4-pg16)
docker compose up -d

# Vérifier l'état de santé du conteneur (doit être healthy sur 127.0.0.1:5432)
docker compose ps
```

### 3. Ingestion du corpus documentaire (Idempotente)

```bash
# Ingestion du manuel SAN (exécute automatiquement les migrations db/migrations/001_initial_schema.sql)
uv run python scripts/ingest_corpus.py

# Relancer la commande pour vérifier l'idempotence (aucun doublon) :
uv run python scripts/ingest_corpus.py
# -> Affiche : [IDEMPOTENT] Document 'SAN-MAN-001' is already up-to-date.
```

### 4. Rapport de comparaison avec le prototype legacy

Exécute les 10 questions de référence sur le prototype legacy et la nouvelle base pgvector pour évaluer le taux de concordance :

```bash
uv run python scripts/compare_with_legacy.py
```

### 5. Exécution des tests automatisés

```bash
# Tests unitaires purs (sans dépendance à Docker)
uv run pytest -m "not integration"

# Suite complète incluant le test d'intégration pgvector en direct
uv run pytest

# Linter et formatage du code
uv run ruff check .
```

### 6. Interface Streamlit

```bash
# Lancement de l'interface Streamlit (connectée à PostgreSQL + pgvector)
uv run streamlit run legacy/app.py
```
