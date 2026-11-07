# 04 - Cartographie et Gouvernance des Flux de Données

## 1. Cartographie des Données en Circulation

Ce document détaille la trajectoire des flux de données entre les différents composants techniques du système **MaintiDoc**, les protocoles de communication employés, la nature des éléments persistés, les politiques de purge et les règles strictes de journalisation.

```mermaid
flowchart LR
    subgraph CLIENT["Poste Client"]
        STREAMLIT["Streamlit UI"]
    end

    subgraph BACKEND["Backend & Orchestration"]
        FASTAPI["FastAPI Gateway"]
        LANGGRAPH["LangGraph Engine"]
    end

    subgraph STORAGE["Stockage Persistant"]
        MINIO[("MinIO S3")]
        QDRANT[("Qdrant Vector DB")]
        PG[("PostgreSQL")]
    end

    subgraph MODELS["Services d'Inférence"]
        VLM["vLLM (Qwen2.5-VL-7B)"]
        EMBED["BGE-M3 / CLIP / Reranker"]
    end

    subgraph CMMS["GMAO"]
        MCP["MCP Server"]
    end

    subgraph OBS["Observabilité"]
        MLFLOW["MLflow Tracking"]
    end

    STREAMLIT -->|"HTTPS / WSS (JSON + Multipart Image)"| FASTAPI
    FASTAPI -->|"Python in-memory call"| LANGGRAPH
    LANGGRAPH -->|"HTTP REST / OpenAI-compatible API"| VLM
    LANGGRAPH -->|"gRPC / HTTP REST"| QDRANT
    LANGGRAPH -->|"PyTorch / ONNX in-process"| EMBED
    LANGGRAPH -->|"JSON-RPC via stdio / HTTP"| MCP
    LANGGRAPH -->|"SQL (AsyncPG / SQLAlchemy)"| PG
    FASTAPI -->|"S3 API (MinIO Client)"| MINIO
    MCP -->|"SQL (Connexion dédiée GMAO)"| PG
    LANGGRAPH -.->|"REST API (Métadonnées uniquement)"| MLFLOW
```

---

## 2. Matrice des Flux de Données en Transit

| Canal / Lien | Source | Destination | Protocole | Payload Transporté | Sensibilité |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **F1 : Requête Utilisateur** | Streamlit | FastAPI | HTTPS / WSS | Token JWT, question texte, photo encodée (JPEG/PNG), identifiant session | Élevée (Session, photo) |
| **F2 : Checkpoint d'État** | LangGraph | PostgreSQL | TCP / SQL | État sérialisé du graphe, compteurs de budget, variables d'étape, HMAC token | Interne (Session) |
| **F3 : Indexation Offline** | Pipeline Ingestion | MinIO / Qdrant | S3 API / gRPC | Fichiers PDF, figures découpées, vecteurs denses/sparse, métadonnées RBAC | Documentation technique |
| **F4 : Requête Vectorielle** | LangGraph | Qdrant | gRPC / HTTP | Vecteur de recherche, filtre booléen RBAC (`access_group`), Top-K | Faible |
| **F5 : Contexte RAG & VLM** | LangGraph | vLLM Engine | HTTP / REST | Contexte documentaire filtré, balises XML, photo normalisée, prompt système | Interne |
| **F6 : Outils GMAO** | LangGraph | MCP Server | JSON-RPC | Paramètres de fonctions (`equipment_id`, `approval_token`, `idempotency_key`) | Modérée (Maintenance) |
| **F7 : Écriture Ticket** | MCP Server | PostgreSQL (GMAO) | TCP / SQL | Ordre de travail, équipement, descriptif incident, horodatage, auteur | Opérationnelle |
| **F8 : Télémétrie** | LangGraph / API | MLflow | HTTP / REST | Latences, volumétries de tokens, statuts d'exécution, scores de similarité | Faible (Anonyme) |

---

## 3. Typologie des Données Persistées et Politiques de Rétention

Pour respecter les exigences de sobriété des données et garantir la sécurité du système d'information, les données stockées sont catégorisées selon leur criticité et soumises à un cycle de vie contrôlé :

| Entrepôt | Données Stockées | Rôle Fonctionnel | Durée de Conservation (TTL) | Politique de Purge |
| :--- | :--- | :--- | :--- | :--- |
| **MinIO (S3)** | Documents PDF techniques d'origine, schémas vectoriels, imagettes des figures extraites. | Source de vérité documentaire pour consultation et affichage des preuves. | Permanente (durée de vie du modèle d'équipement). | Archivage ou suppression lors du retrait de l'équipement du catalogue de maintenance. |
| **MinIO (Bucket Temp)** | Photos brutes envoyées par les techniciens lors de leurs requêtes. | Analyse visuelle immédiate par le VLM et traçabilité du brouillon de ticket. | **7 jours glissants** | Purge automatique par règle de cycle de vie S3 (*Object Lifecycle Rule*). |
| **Qdrant** | Vecteurs denses (1024 dim), vecteurs sparse BGE-M3, embeddings CLIP, métadonnées textuelles (chunks, page, figure_id, groupe RBAC). | Recherche sémantique et multimodale instantanée. | Permanente (alignée sur les documents sources). | Réindexation globale lors de la mise à jour d'un manuel constructeur. |
| **PostgreSQL (`checkpoints`)** | États d'exécution sérialisés des sessions LangGraph, historiques de dialogue de session. | Reprise sur panne et mise en attente pour validation humaine (*Human-in-the-Loop*). | **48 heures** | Script planifié de nettoyage (Cron job) supprimant les threads inactifs depuis plus de 48h. |
| **PostgreSQL (`cmms_tickets`)** | Enregistrements des tickets de maintenance approuvés (titre, description, équipement, horodatage, statut). | Système d'enregistrement officiel des interventions. | Définie par la politique de la GMAO (ex. 5 ans). | Gestion autonome par la base de données métier de l'entreprise. |
| **PostgreSQL (`audit_tokens`)** | Enregistrements des tokens HMAC d'approbation et des clés d'idempotence consommées. | Prévention du rejeu et audit de conformité légale de signature d'ordres de travail. | **90 jours** | Purge automatique des enregistrements dont la date d'expiration est échue depuis > 90 jours. |

---

## 4. Politique de Journalisation et d'Observabilité

> [!CAUTION]
> **Règle Fondamentale de Confidentialité et d'Intégrité :**
> Aucun contenu brut de communication (prompts complets rédigés par l'utilisateur, photographies brutes en pleine résolution, documents techniques complets non tronqués) ne doit transiter vers les outils de journalisation ou les tableaux de bord de suivi (MLflow).

### 4.1 Données Strictement Autorisées à la Journalisation (Whitelist Métadonnées)
Les journaux applicatifs et les traces de télémétrie MLflow collectent exclusivement des métadonnées quantitatives et structurelles :
- **Identifiants techniques :** `session_id`, `thread_id`, `run_id`, identifiant pseudonymisé du technicien (`user_hash = SHA256(user_id + Salt)`).
- **Compteurs de ressources :**
  - Nombre de tokens en entrée (*prompt tokens*) et en sortie (*completion tokens*).
  - Compteur d'appels VLM (`llm_calls_count` $\le 6$).
  - Compteur d'appels MCP (`mcp_calls_count` $\le 3$).
- **Métriques temporelles :**
  - Latence totale de bout en bout (ms).
  - Temps d'encodage des embeddings, latence de recherche Qdrant, temps de passage dans le Reranker, latence de génération vLLM.
- **Métadonnées de recherche RAG :**
  - Nombre de chunks candidats récupérés ($K$).
  - Score de pertinence maximal et moyen après reranking.
  - Famille d'équipement interrogée (`pompes` ou `compresseurs`).
- **Événements d'audit :**
  - Nom de l'outil MCP invoqué (ex. `get_equipment_history`).
  - Statut de l'appel (SUCCÈS / ÉCHEC / TIMEOUT).
  - Résultat de l'approbation humaine (`APPROVED`, `REJECTED`, `EXPIRED`).
  - Clé d'idempotence (UUID) associée au ticket généré.

### 4.2 Données Strictement Proscrites des Logs (Blacklist Contenu Brut)
- Prompts bruts formulés en langage naturel.
- Réponses intégrales générées par le VLM.
- Fichiers images bruts (JPEG/PNG) ou flux binaires encodés en base64.
- Contenu textuel intégral des chunks de documentation technique.
- Secrets applicatifs, clés HMAC de signature, jetons JWT décodés.

