# 02 - Architecture Technique et Agentique

## 1. Vue d'Ensemble des Composants

L'architecture de **MaintiDoc** repose sur un découpage modulaire assurant une séparation étanche entre l'interface utilisateur, la passerelle d'orchestration, les moteurs d'indexation multimodaux, le serveur d'inférence de vision-langage et le serveur MCP connecté au système d'information de maintenance (GMAO).

```mermaid
flowchart TB
    subgraph UI_LAYER["Couche Présentation"]
        UI["Interface Technicien (Streamlit)"]
    end

    subgraph API_GATEWAY["Passerelle API & Authentification"]
        API["API Gateway (FastAPI)"]
        AUTH["Contrôle d'accès & RBAC Validator"]
    end

    subgraph AGENT_CORE["Moteur Agentique (LangGraph)"]
        WORKFLOW["Graphe d'Exécution LangGraph"]
        CHECKPOINTER[("PostgreSQL Checkpointer")]
        GUARD["Garde-fous Budgets & Timeout"]
    end

    subgraph INFERENCE_LAYER["Inférence Multimodale"]
        VLM["Moteur Inférence VLM (vLLM)\nQwen2.5-VL-7B-Instruct"]
        RERANKER["Moteur Reranking\nBGE-Reranker-v2-m3"]
        EMBED_TEXT["Embeddings Texte\nBGE-M3"]
        EMBED_VISION["Embeddings Vision\nMultilingual CLIP"]
    end

    subgraph DATA_STORES["Stockage Persistant"]
        QDRANT[("Qdrant Vector DB\nCollections Pompes & Compresseurs")]
        MINIO[("MinIO S3\nDocuments PDF & Figures Extraites")]
        PG_DB[("PostgreSQL GMAO & Audit Logs")]
    end

    subgraph MCP_INTEGRATION["Système Externe (GMAO)"]
        MCP_SERVER["Serveur MCP (GMAO Simulator)"]
    end

    subgraph OBSERVABILITY["Observabilité & Métadonnées"]
        MLFLOW["Serveur de Tracking MLflow"]
    end

    UI <-->|"HTTP / WebSocket"| API
    API --> AUTH
    AUTH --> WORKFLOW
    WORKFLOW <--> CHECKPOINTER
    WORKFLOW --> GUARD
    WORKFLOW <-->|"Inférence VLM"| VLM
    WORKFLOW <-->|"Reranking"| RERANKER
    WORKFLOW <-->|"Hybrid Vector Search"| QDRANT
    WORKFLOW <-->|"JSON-RPC / stdio"| MCP_SERVER
    MCP_SERVER <-->|"Lecture / Écriture sécurisée"| PG_DB
    WORKFLOW -.->|"Journalisation métadonnées"| MLFLOW
    API -.->|"Récupération images / figures"| MINIO
```

---

## 2. Architecture Détaillée du Graphe Agentique (LangGraph)

Le cycle de raisonnement est modélisé sous la forme d'un graphe d'états fini orchestré par **LangGraph**. Il intègre une limitation stricte des boucles, une interruption explicite pour validation humaine (*Human-in-the-Loop* - HITL) et une branche de secours en cas d'erreur ou d'épuisement des budgets.

```mermaid
flowchart TD
    START([Début de session]) --> B_CHECK{"Vérification Budgets\n(LLM <= 6, MCP <= 3, t < 60s)"}
    
    B_CHECK -- "Budgets OK" --> CLASSIFY["classify_intent\n(Analyse du besoin & extraction entités)"]
    B_CHECK -- "Budget dépassé" --> FALLBACK["fallback_budget_exhausted\n(Synthèse dégradée + alerte)"]

    CLASSIFY --> ROUTE_INTENT{"Aiguillage selon intention"}
    
    ROUTE_INTENT -- "Besoin documentation" --> RETRIEVE["retrieve_documentation\n(Qdrant Hybrid Search + Reranker)"]
    ROUTE_INTENT -- "Besoin GMAO" --> CALL_MCP["call_mcp_tools\n(get_equipment_history / get_open_tickets)"]
    ROUTE_INTENT -- "Analyse photo seule" --> VLM_ANALYZE["analyze_visual_features\n(Lecture plaque / manomètre / voyant)"]
    ROUTE_INTENT -- "Demande ticket direct" --> PREPARE_TICKET["prepare_ticket_draft\n(Génération payload + HMAC Token)"]

    RETRIEVE --> SYNTHESIS["synthesize_answer\n(Génération avec citations strictes)"]
    CALL_MCP --> SYNTHESIS
    VLM_ANALYZE --> SYNTHESIS

    SYNTHESIS --> NEED_TICKET{"Ticket suggéré ou requis ?"}
    NEED_TICKET -- "Non" --> END_SUCCESS([Fin de réponse])
    NEED_TICKET -- "Oui" --> PREPARE_TICKET

    PREPARE_TICKET --> INTERRUPT_NODE["await_human_approval\n(LangGraph interrupt() - Pause)"]

    INTERRUPT_NODE --> HUMAN_DECISION{"Action du Technicien"}
    
    HUMAN_DECISION -- "Refusé ou annulé" --> CANCEL_TICKET["cancel_ticket_action\n(Nettoyage état)"] --> END_SUCCESS
    HUMAN_DECISION -- "Approuvé avec token valide" --> EXECUTE_TICKET["submit_ticket_mcp\n(create_ticket avec token + clé idempotence)"]

    EXECUTE_TICKET --> NOTIFY_RESULT["notify_ticket_created\n(Confirmation GMAO)"] --> END_SUCCESS
    FALLBACK --> END_ERROR([Fin avec avertissement])
```

### Règles de Transition et Compteurs d'États :
- **Compteur `llm_calls_count` :** Incrémenté à chaque sollicitation de `Qwen2.5-VL-7B-Instruct`. Si la valeur atteint `6`, le graphe bifurque vers `fallback_budget_exhausted`.
- **Compteur `mcp_calls_count` :** Incrémenté à chaque invocation d'outil MCP (`get_equipment_history`, `get_open_tickets`). Si la valeur atteint `3`, aucune requête outil supplémentaire n'est admise.
- **Minuteur global `elapsed_time` :** Calculé à l'entrée de chaque nœud ; si `t >= 60.0` secondes, déclenchement immédiat de la sortie de repli.
- **Interruption `interrupt()` :** Suspend l'exécution du workflow, persiste l'état du graphe dans PostgreSQL et libère les ressources de calcul en attendant le callback utilisateur.

---

## 3. Flux de Données : De l'Ingestion à la Réponse Utilisateur

Le traitement des données documentaires et visuelles s'articule en deux phases distinctes : un pipeline d'ingestion asynchrone (offline) et un pipeline de requête/réponse interactif (online).

```mermaid
sequenceDiagram
    autonumber
    participant DOC as Manuels & Schémas (PDF)
    participant ING as Pipeline d'Ingestion
    participant MINIO as MinIO Storage
    participant QDRANT as Qdrant Vector DB
    participant USER as Technicien (Streamlit)
    participant API as FastAPI / LangGraph
    participant EMBED as Moteurs Embeddings (BGE-M3 / CLIP)
    participant RERANK as BGE-Reranker-v2-m3
    participant VLM as Qwen2.5-VL-7B-Instruct

    Note over DOC,QDRANT: Phase Offline : Ingestion & Indexation
    DOC->>ING: Dépôt des documents techniques
    ING->>ING: Découpage textuel + PyMuPDF / OCR local
    ING->>ING: Extraction des schémas, tables et figures
    ING->>MINIO: Sauvegarde des PDF sources et images isolées
    ING->>EMBED: Calcul vecteurs texte (dense/sparse) + vecteurs figures (CLIP)
    EMBED-->>ING: Vecteurs + représentations creuses
    ING->>QDRANT: Indexation multimodale avec payload RBAC (famille, page, figure_id)

    Note over USER,VLM: Phase Online : Requête et Résolution
    USER->>API: Question technique + Photo optionnelle + Jeton JWT
    API->>API: Extraction rôle utilisateur (ex. techniciens_pompes)
    API->>EMBED: Encodage requête texte (BGE-M3) et image (CLIP)
    EMBED-->>API: Vecteurs de recherche
    API->>QDRANT: Recherche hybride dense/sparse avec pré-filtrage RBAC strict
    QDRANT-->>API: Top-K candidats documentaires et figures
    API->>RERANK: Reranking croisé (Requête, Chunks textuels & métadonnées)
    RERANK-->>API: Top-N passages les plus pertinents
    API->>VLM: Contexte documenté + Photo + Consignes strictes d'ancrage
    VLM-->>API: Synthèse rédigée + Citations explicites [Doc, Page, Figure]
    API->>USER: Affichage réponse, images référencées et citations vérifiables
```

---

## 4. Séquence de Création de Ticket avec Approbation Humaine Sécurisée

La création d'un ticket de maintenance constitue une action critique modifiant le système d'enregistrement d'entreprise (GMAO). Pour prévenir toute génération automatique incontrôlée, tout rejeu ou toute usurpation d'identité, la séquence repose sur une signature cryptographique temporaire et une clé d'idempotence.

```mermaid
sequenceDiagram
    autonumber
    actor Tech as Technicien (Streamlit)
    participant API as FastAPI Gateway
    participant LG as LangGraph Engine (Paused)
    participant PG as PostgreSQL (Checkpoints)
    participant MCP as Serveur MCP (GMAO)

    Tech->>API: "La garniture PUMP-401A fuit après 500h, prépare un ticket"
    API->>LG: Exécution jusqu'au nœud prepare_ticket_draft
    LG->>LG: Détection du besoin de maintenance & rédaction du brouillon
    LG->>LG: Calcul de l'empreinte : H = SHA256(user_id + equip_id + draft_payload)
    LG->>LG: Signature HMAC-SHA256(H + expiry_ts, Secret_Key) -> approval_token
    LG->>PG: Sauvegarde du checkpoint & mise en attente (interrupt)
    LG-->>API: Brouillon de ticket + approval_token (validité 15 min)
    API-->>Tech: Affichage du brouillon pour révision et validation

    alt Cas 1 : Rejet par le technicien
        Tech->>API: Clic "Annuler le ticket"
        API->>LG: Reprise du graphe avec command(resume={"action": "rejected"})
        LG->>PG: Clôture du workflow avec statut 'CANCELLED'
        LG-->>API: Workflow terminé sans modification GMAO
        API-->>Tech: Notification : Brouillon abandonné
    else Cas 2 : Approbation par le technicien
        Tech->>API: Clic "Approuver et créer le ticket" (soumission de l'approval_token)
        API->>API: Vérification validité temporelle et identité de session
        API->>LG: Reprise du graphe avec command(resume={"action": "approved", "token": approval_token})
        LG->>LG: Vérification de l'intégrité du token HMAC
        LG->>LG: Calcul de la clé d'idempotence : idempotency_key = UUIDv5(approval_token)
        LG->>MCP: create_ticket(equipment_id, title, desc, approval_token, idempotency_key)
        
        Note over MCP: Le serveur MCP vérifie l'unicité de idempotency_key
        alt Première tentative d'écriture
            MCP->>PG: Insertion du ticket dans la base GMAO
            MCP-->>LG: {status: "CREATED", ticket_id: "TICK-2026-9041"}
        else Tentative doublon (double clic ou retry)
            MCP->>PG: Détection clé idempotence existante
            MCP-->>LG: {status: "DUPLICATE_IGNORED", ticket_id: "TICK-2026-9041"}
        end

        LG->>PG: Mise à jour checkpoint final 'COMPLETED'
        LG-->>API: Résultat ticket
        API-->>Tech: Confirmation : Ticket TICK-2026-9041 validé dans la GMAO
    end
```

### Propriétés de Sécurité du Mécanisme d'Approbation :
1. **Liaison cryptographique forte :** L'`approval_token` est calculé selon $HMAC(K, \text{user\_id} \parallel \text{equipment\_id} \parallel SHA256(\text{title} \parallel \text{description}) \parallel \text{timestamp})$. Toute modification du texte ou de l'équipement invalide le jeton.
2. **Expiration temporelle :** Le jeton est assorti d'une durée de vie stricte de 15 minutes.
3. **Idempotence :** La clé d'idempotence dérivée de manière déterministe garantit qu'une double transmission de la requête réseau ne générera qu'un seul et unique enregistrement dans la base de données.

