# 08 - Feuille de Route et Jalons d'Implémentation (Roadmap)

Ce document établit la planification par jalons opérationnels (*Milestones*) pour le développement, la validation et l'intégration du système **MaintiDoc**.

```mermaid
flowchart LR
    M0["M0 : Cadrage & Architecture (Validé)"] --> M1["M1 : Socle Infra & Ingestion"]
    M1 --> M2["M2 : Serveur MCP & GMAO"]
    M2 --> M3["M3 : Agent LangGraph & HITL"]
    M3 --> M4["M4 : Reranker & Évaluation Ragas"]
    M4 --> M5["M5 : Interface Streamlit & Recette"]
```

---

## 1. Découpage des Jalons

### Jalon M0 : Cadrage, Gouvernance et Architecture (Terminé)
- **Objectif :** Formalisation exhaustive des spécifications, diagrammes, risques, flux et décisions d'architecture.
- **Livrables :** Dossier `docs/` complet (documents 01 à 08).
- **Critère d'acceptation :** Revue d'architecture approuvée sans ambiguïté sur le périmètre ni sur les mécanismes de sécurité.

### Jalon M1 : Socle d'Infrastructure et Ingestion Documentaire
- **Objectif :** Déploiement de l'environnement conteneurisé et pipeline d'ingestion multimodale.
- **Tâches :**
  - Configuration de `docker-compose.yml` (Qdrant, MinIO, PostgreSQL, MLflow).
  - Déploiement du moteur d'inférence `vLLM` pour `Qwen2.5-VL-7B-Instruct` sur GPU 24 Go avec test de charge mémoire.
  - Script d'ingestion PyMuPDF + OCR local extrayant textes, tables et figures avec découpage sémantique.
  - Indexation multimodale dans Qdrant avec calcul des vecteurs BGE-M3 (dense/sparse), CLIP et métadonnées RBAC.
- **Critère d'acceptation :** 100% des documents du corpus initial (30 à 50 manuels) indexés dans Qdrant avec vérification visuelle des figures stockées sur MinIO.

### Jalon M2 : Serveur MCP et Simulation GMAO
- **Objectif :** Mise à disposition des outils d'entreprise standardisés pour la maintenance.
- **Tâches :**
  - Schéma relationnel PostgreSQL de la GMAO simulée (tables `equipments`, `interventions_history`, `open_tickets`, `idempotency_audit`).
  - Développement du serveur MCP exposant les 3 outils : `get_equipment_history`, `get_open_tickets`, `create_ticket`.
  - Intégration du vérificateur de jeton HMAC et du gestionnaire d'idempotence (`UUIDv5`).
- **Critère d'acceptation :** Tests unitaires pytest validant l'étanchéité des outils, le rejet des tokens expirés ou falsifiés et la détection sans faille des doublons d'insertion.

### Jalon M3 : Orchestration Agentique LangGraph et Garde-fous
- **Objectif :** Assemblage du graphe d'états fini, gestion des interruptions et contrôle budgétaire.
- **Tâches :**
  - Implémentation du `StateGraph` LangGraph avec checkpointer PostgreSQL (`PostgresSaver`).
  - Nœuds d'aiguillage d'intention, de recherche vectorielle avec pré-filtrage RBAC et d'appel aux outils MCP.
  - Garde-fous de limitation : compteur d'appels LLM ($\le 6$), compteur MCP ($\le 3$) et minuteur global (timeout 60 s).
  - Nœud `interrupt()` pour la confirmation humaine de ticket et génération du jeton cryptographique.
- **Critère d'acceptation :** Couverture de test démontrant l'arrêt propre du graphe dès l'atteinte d'un plafond budgétaire et reprise d'état sans perte après interruption humaine.

### Jalon M4 : Spécialisation du Reranker et Qualification Métrologique
- **Objectif :** Fine-tuning du modèle BGE-Reranker-v2-m3 et validation objective du taux d'ancrage.
- **Tâches :**
  - Constitution du dataset de triplets industriels annotés (100 cas d'évaluation + paires d'entraînement).
  - Entraînement supervisé du cross-encoder BGE-Reranker avec suivi de perte et MRR sous MLflow.
  - Exécution du banc d'évaluation Ragas / G-Eval sur le Golden Testset.
- **Critère d'acceptation :** Validation des cibles métriques : *Grounding Rate* $\ge 95\%$, précision des citations $\ge 90\%$, et taux de fuite RBAC strictement nul ($0\%$).

### Jalon M5 : Interface Utilisateur Streamlit et Recette Sécurité
- **Objectif :** Livraison de l'application complète conteneurisée prête pour la recette technique.
- **Tâches :**
  - Interface Streamlit connectée à l'API FastAPI (chat réactif, visualisation des schémas/figures cités, panneau de relecture et bouton de confirmation de ticket).
  - Gestion du cycle de vie du token d'approbation (décompte 15 min dans l'interface).
  - Audit de sécurité : tests d'injection adverse (prompts textes, inscriptions sur images OCR, réponses MCP altérées).
  - Validation de la politique de non-journalisation de contenus bruts dans MLflow.
- **Critère d'acceptation :** Démonstrateur bout-en-bout fonctionnel déployable en une commande (`docker compose up --build`), validé par un test d'acceptation opérationnelle.

