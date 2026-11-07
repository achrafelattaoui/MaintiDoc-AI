# 05 - Registre des Décisions d'Architecture (ADR)

Ce document consigne les Décisions d'Architecture Logicielle (*Architecture Decision Records* - ADR) prises pour le projet **MaintiDoc**. Chaque fiche synthétise le contexte, la décision retenue, les alternatives écartées et les justifications techniques et opérationnelles associées.

---

## ADR-001 : Choix du Modèle Vision-Langage (VLM) – Qwen2.5-VL-7B-Instruct

### Statut
Accepté

### Contexte
Le système doit être capable de raisonner à la fois sur des questions textuelles techniques en français et sur des photographies de plaques constructeurs, de manomètres analogiques, d'écrans de contrôle et de schémas industriels (P&ID). La solution doit s'exécuter localement sur un matériel dédié (serveur mono-GPU 24 Go de VRAM) sans exfiltration vers des API cloud tierces pour des motifs de confidentialité industrielle.

### Décision
Adoption du modèle unifié à poids ouverts **Qwen2.5-VL-7B-Instruct**, déployé via le moteur d'inférence haute performance **vLLM** (ou SGLang) avec quantification AWQ ou FP8.

### Alternatives Écartées
- **API Cloud Propriétaires (OpenAI GPT-4o, Anthropic Claude 3.5 Sonnet) :** Écartées en raison des contraintes d'étanchéité du réseau d'atelier, de dépendance externe, de latence variable et de conformité stricte vis-à-vis des données techniques internes.
- **LLaVA-NeXT / LLaVA-1.6-7B :** Écarté pour ses performances moindres sur la lecture de textes denses dans les images (OCR fin de plaques signalétiques) et ses limites sur les contextes multilingues français.
- **Modèles de taille supérieure (Qwen2.5-VL-72B, Llama-3.2-90B-Vision) :** Écartés car incompatibles avec l'enveloppe matérielle cible (nécessiteraient un cluster multi-GPU A100/H100 prohibitif en environnement d'atelier).

### Conséquences
- **Positives :** Excellente capacité native de localisation visuelle et d'OCR multilingue ; respect de la souveraineté locale des données ; empreinte mémoire optimisée pour 24 Go de VRAM.
- **À surveiller :** Nécessite une validation fine du dimensionnement mémoire KV Cache sous vLLM en cas de batching concurrent.

---

## ADR-002 : Choix de la Base Vectorielle – Qdrant

### Statut
Accepté

### Contexte
Le système nécessite une base vectorielle capable d'effectuer des recherches hybrides (vecteurs denses sémantiques et vecteurs creux/sparse pour les termes lexicaux exacts tels que les références de pièces et codes d'erreur), tout en garantissant un cloisonnement strict des accès par groupe métier (`techniciens_pompes`, `techniciens_compresseurs`).

### Décision
Retenir **Qdrant** comme base de données vectorielle dédiée, déployée en conteneur autonome.

### Alternatives Écartées
- **PostgreSQL avec extension `pgvector` :** Bien qu'unifiant le stockage, `pgvector` présente des limites de performances et d'expressivité sur la recherche hybride dense/sparse native combinée à des filtres de métadonnées stricts à l'échelle de graphes HNSW.
- **ChromaDB :** Écarté pour ses limitations sur les fonctionnalités de filtrage avancé en production et l'absence de moteur Rust natif pour la haute concurrence.
- **Milvus :** Écarté car surdimensionné et trop complexe à administrer (dépendances MinIO/Etcd multiples, consommation de ressources excessive pour un corpus de 30 à 50 documents).

### Conséquences
- **Positives :** Filtrage par métadonnées appliqué au cœur de l'index HNSW (aucun compromis sur le rappel lors du pré-filtrage RBAC) ; support natif des vecteurs sparse BGE-M3 ; API gRPC/REST ultra-rapide et légère en ressources.
- **À surveiller :** Gestion d'un composant conteneurisé dédié supplémentaire à superviser aux côtés de PostgreSQL.

---

## ADR-003 : Choix de l'Orchestrateur Agentique – LangGraph

### Statut
Accepté

### Contexte
La logique de résolution documentaire exige des boucles de raisonnement conditionnelles, un contrôle strict du nombre d'itérations, la capacité d'interrompre l'exécution pour attendre une approbation humaine (*Human-in-the-Loop* - HITL) et la persistance de l'état du dialogue pour reprise asynchrone après plusieurs minutes ou heures.

### Décision
Utilisation de **LangGraph** adossé à un checkpointer persistant **PostgreSQL**.

### Alternatives Écartées
- **LangChain Standard (Chains/LCEL linéaire) :** Incapable de gérer élégamment les cycles, les retours en arrière, les états complexes et les interruptions asynchrones d'approbation humaine.
- **CrewAI :** Orienté collaboration multi-agents autonomes basée sur des rôles anthropomorphiques, difficile à contraindre sur des flux industriels déterministes et non prédictible sur les budgets d'appels.
- **AutoGen :** Écosystème axé sur la conversation libre multi-agents, engendrant un risque majeur de boucles incontrôlées et de dépassement des budgets d'inférence.

### Conséquences
- **Positives :** Contrôle déterministe sous forme de graphe d'états fini (FSM) ; primitive native `interrupt()` permettant de libérer les ressources de calcul pendant l'attente du technicien ; reprise transparente sur panne via PostgreSQL.
- **À surveiller :** Courbe d'apprentissage liée à la gestion fine de l'état (`StateGraph`) et à la synchronisation des schémas de mise à jour des nœuds.

---

## ADR-004 : Stratégie de Reranking Multilingue et Fine-Tuning – BGE-Reranker-v2-m3

### Statut
Accepté

### Contexte
La recherche hybride préliminaire (Qdrant) extrait un Top-K large de segments documentaires. Le domaine industriel comporte un vocabulaire hautement technique, des acronymes spécifiques et des formulations en français qui nécessitent une étape de réordonnancement croisé (*cross-encoder*) avant injection dans le VLM pour maximiser la pertinence et réduire la taille de fenêtre de contexte.

### Décision
Adoption du modèle **BGE-Reranker-v2-m3** exécuté localement, avec un plan d'entraînement supervisé (fine-tuning) sur un jeu de données spécifique composé de triplets industriels (Requête, Passage Pertinent, Passages Non Pertinents).

### Alternatives Écartées
- **Absence de Reranker (Confiance aveugle au Top-K vectoriel) :** Conduirait à injecter des passages bruités dans le VLM, provoquant des hallucinations et diluant les références de pages exactes.
- **Cohere Rerank API :** Écartée pour les mêmes impératifs d'étanchéité réseau et de souveraineté des données industrielles que les LLMs hébergés.
- **Cross-Encoder Mono-langue Anglais (ex. MS-MARCO MiniLM) :** Inadapté au corpus rédigé en langue française et aux terminologies européennes de maintenance.

### Conséquences
- **Positives :** Réduction drastique du bruit documentaire injecté dans le VLM ; amélioration nette du taux d'ancrage (*Grounding Rate*) ; modèle compact facilement entraînable sur GPU standard.
- **À surveiller :** Nécessite la constitution préalable d'un jeu de données d'évaluation et d'entraînement représentatif des pannes pompes et compresseurs.

---

## ADR-005 : Contrôle d'Accès Documentaire par Pré-Filtrage RBAC Strict (Pre-Filtering)

### Statut
Accepté

### Contexte
Les techniciens sont cloisonnés selon leur spécialité (`techniciens_pompes`, `techniciens_compresseurs`, `responsables`). Il est impératif d'empêcher formellement la divulgation de documents appartenant à une famille non autorisée.

### Décision
Appliquer un **pré-filtrage strict (Pre-Filtering)** au niveau de la couche d'indexation vectorielle Qdrant. La clause de filtre booléen sur le payload (`access_group`) est injectée directement dans la requête de recherche avant toute exploration du graphe de similarité HNSW.

### Alternatives Écartées
- **Post-Filtrage applicatif (Filtrage après recherche) :** Effectuer une recherche globale Top-K puis éliminer en Python les chunks non autorisés. Cette approche est formellement rejetée car elle souffre du phénomène de « famine de résultats » : si le Top-K initial est monopolisé par des documents non autorisés, le technicien se retrouve avec zéro résultat alors que des documents pertinents existent dans son périmètre.
- **Bases Qdrant distinctes par groupe :** Complexité opérationnelle disproportionnée pour la maintenance des collections et l'évolution des profils multi-groupes (ex. profil superviseur).

### Conséquences
- **Positives :** Garantie mathématique de non-divulgation de données hors groupe ; aucun phénomène de famine de résultats ; exploitation optimale des capacités de filtrage unifié de Qdrant.
- **À surveiller :** Obligation d'étiqueter avec rigueur absolue la métadonnée `access_group` dès la phase d'ingestion des documents.

---

## ADR-006 : Standardisation des Intégrations GMAO via le Protocole MCP

### Statut
Accepté

### Contexte
Le système doit interagir avec le système de maintenance (GMAO) pour lire l'historique d'un équipement, identifier les tickets ouverts et soumettre de nouvelles demandes d'intervention, sans coupler étroitement la logique de l'agent aux schémas de base de données propriétaires de la GMAO.

### Décision
Encapsuler les interactions d'entreprise derrière le standard ouvert **Model Context Protocol (MCP)**, en développant un serveur MCP dédié exposant une interface d'outils normalisée :
- `get_equipment_history(equipment_id)`
- `get_open_tickets(equipment_id)`
- `create_ticket(equipment_id, title, description, approval_token)`

### Alternatives Écartées
- **Appels directs aux tables SQL de la GMAO depuis le graphe :** Crée un couplage fort, expose la base de production à des requêtes imprévues générées par l'agent et contourne la logique métier applicative.
- **Endpoints REST sur-mesure sans standard :** Multiplie les contrats d'interfaces ad-hoc et rend difficile le remplacement futur de l'orchestrateur ou l'ajout de nouveaux outils.

### Conséquences
- **Positives :** Interopérabilité immédiate avec l'écosystème d'outils modernes pour agents IA ; isolation stricte de la logique métier de la GMAO ; auditabilité aisée des échanges JSON-RPC.
- **À surveiller :** Maintien de la cohérence des versions du SDK MCP et gestion des timeouts sur les processus d'outils.

---

## ADR-007 : Validation d'Action Critique par Jeton Cryptographique HMAC et Clé d'Idempotence

### Statut
Accepté

### Contexte
L'écriture dans la GMAO (`create_ticket`) ne doit en aucun cas être déclenchée de façon autonome par l'IA. Elle exige une action délibérée du technicien. De plus, les aléas réseau (clic répété sur le bouton d'interface, coupure de connexion avec rejeu) ne doivent jamais générer de tickets doublons.

### Décision
Mettre en œuvre un protocole d'approbation à double verrou :
1. **Liaison cryptographique par `approval_token` :** Jeton HMAC-SHA256 émis par le backend scellant l'identité de l'opérateur, l'identifiant machine, le hash du texte du ticket et un horodatage d'expiration (15 min).
2. **Clé d'idempotence (`idempotency_key`) :** Dérivée de manière déterministe à partir du jeton d'approbation et transmise au serveur MCP pour empêcher tout doublon d'écriture en base.

### Alternatives Écartées
- **Confirmation simple par variable d'état en mémoire :** Vulnérable au rejeu, ne lie pas l'approbation au contenu textuel exact du ticket révisé et échoue si le conteneur applicatif redémarre pendant l'attente.
- **Validation purement déclarative par le modèle :** Laisser le modèle décider si l'utilisateur a dit « oui » viole le principe de non-délégation des opérations critiques à une IA probabiliste.

### Conséquences
- **Positives :** Impossibilité de falsifier ou de modifier le ticket entre sa revue et sa validation ; protection totale contre les doubles soumissions accidentelles ; traçabilité probante de l'action humaine.
- **À surveiller :** L'interface utilisateur doit gérer l'affichage clair du compte à rebours de validité du jeton (15 minutes).

