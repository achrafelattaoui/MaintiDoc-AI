# MaintiDoc

Assistant documentaire multimodal et agentique pour la maintenance industrielle (pompes centrifuges et compresseurs d'air).

> [!IMPORTANT]
> **Avertissement de Sécurité & Responsabilité Opérationnelle :**
> MaintiDoc est strictement un système d'aide à la consultation documentaire et à la préparation administrative.
> - Il ne pilote, n'actionne et ne télécommande aucun équipement physique ni automate programmable (PLC / SCADA).
> - Il ne garantit en aucun cas l'exactitude des diagnostics ni la complétude des procédures de dépannage proposées.
> - Il ne remplace ni les habilitations professionnelles, ni les procédures de consignation industrielle (LOTO - *Lockout / Tagout*).
> - Seul un technicien humain qualifié et habilité est responsable des décisions et des interventions sur site.

---

## Architecture du Socle

Le projet s'appuie sur une séparation étanche des responsabilités :
- **FastAPI (`app/api`)** : Point d'entrée REST pour l'application cliente et la gestion des sessions.
- **Workflow & Agents (`app/workflow`)** : Orchestration des flux de décision et des garde-fous d'exécution (LangGraph).
- **RAG & Indexation (`app/rag`)** : Ingestion documentaire, embeddings et recherche multimodale.
- **Client & Serveur MCP (`app/mcp_client`, `mcp_server`)** : Intégration standardisée avec la GMAO.
- **Stockage & Persistance** :
  - **Qdrant** : Base vectorielle avec filtrage par métadonnées RBAC natif (HNSW).
  - **PostgreSQL 16** : Persistance des checkpoints de sessions et base GMAO simulée.
  - **MinIO (S3)** : Stockage des documents sources PDF et des figures extraites.

---

## Prérequis

- **Python** : Version 3.11 ou supérieure recommandée.
- **Gestionnaire d'environnement** : [`uv`](https://docs.astral.sh/uv/) (v0.5+).
- **Conteneurisation** : [Docker](https://www.docker.com/) et Docker Compose v2.

---

## Guide de Démarrage Rapide

### 1. Cloner le dépôt et configurer l'environnement

```bash
# Copier le fichier d'environnement d'exemple
cp .env.example .env
```

### 2. Installer les dépendances avec `uv`

```bash
# Installation de l'environnement virtuel et des dépendances figées
uv sync --all-extras
```

### 3. Démarrer les services d'infrastructure

```bash
# Démarrage de Qdrant, PostgreSQL et MinIO en arrière-plan
docker compose up -d

# Vérifier l'état de santé des conteneurs
docker compose ps
```

Services exposés en local :
- **Qdrant Vector DB** : `http://localhost:6333/dashboard`
- **PostgreSQL 16** : `localhost:5432` (base `maintidoc`)
- **MinIO S3 Console** : `http://localhost:9001` (login/mdp par défaut : `minioadmin` / `minioadmin`)

### 4. Vérifier la conformité du corpus documentaire

Le script valide la cohérence entre le fichier de métadonnées (`data/metadata.csv`) et la présence physique des PDF dans les répertoires de familles (`data/raw/pompes/` et `data/raw/compresseurs/`) :

```bash
uv run python scripts/check_corpus.py
```

### 5. Exécuter la suite de tests unitaires et le linter

```bash
# Lancer les tests unitaires
uv run pytest

# Linter et formater le code avec Ruff
uv run ruff check .
uv run ruff format --check .
```

---

## Structure du Dépôt

```text
maintidoc/
├── app/
│   ├── api/             # Routes FastAPI
│   ├── core/            # Configuration pydantic-settings
│   ├── mcp_client/      # Connecteur client MCP
│   ├── rag/             # Indexation et recherche vectorielle
│   └── workflow/        # Logique de décision et graphe d'états
├── data/
│   ├── raw/             # Manuels d'origine (pompes / compresseurs)
│   ├── processed/       # Chunks et figures extraites
│   └── metadata.csv     # Registre d'indexation du corpus
├── docs/                # Dossier d'architecture et de gouvernance (ADR, risques, flux)
├── eval/                # Datasets de test et métriques d'évaluation
├── mcp_server/          # Serveur MCP (simulation de GMAO)
├── prompts/             # Gabarits de prompts système et d'ancrage
├── scripts/             # Utilitaires d'administration (check_corpus)
├── tests/               # Suite de tests automatisés pytest
├── docker-compose.yml   # Définition des conteneurs d'infrastructure
├── pyproject.toml       # Déclaration des dépendances et outils
└── README.md
```

