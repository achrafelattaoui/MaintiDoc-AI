# 07 - Stratégie d'Évaluation, Métrologie et Fine-Tuning MLOps

Ce document décrit le protocole expérimental, la boucle d'évaluation continue et la méthodologie de spécialisation (fine-tuning) du modèle de réordonnancement pour **MaintiDoc**.

---

## 1. Protocole de Mesure et Métrologie RAG / VLM

Afin de valider les critères de réussite fixés au cadrage sans s'appuyer sur des assertions subjectives, le système met en place un banc de test automatisé basé sur **Ragas** et **MLflow Tracing**.

### 1.1 Dataset d'Évaluation de Référence (Golden Testset)
Un jeu de test annoté de **100 cas d'usage industriels** est constitué :
- 50 cas « Pompes centrifuges » (30 textuels + 20 multimodaux avec photo de plaque/manomètre/panne).
- 50 cas « Compresseurs d'air » (30 textuels + 20 multimodaux).
- Chaque point de test contient :
  - `query` : Question formulateur atelier.
  - `image_path` : Cliché associé (optionnel).
  - `expected_doc_id`, `expected_page`, `expected_figure_id` : Vérité terrain documentaire.
  - `ground_truth_answer` : Réponse cible validée par un expert métier.
  - `authorized_group` : Groupe ayant légitimité à consulter l'information.

### 1.2 Métriques Quantitatives et Seuils d'Acceptation

| Métrique | Formule / Définition | Outil de Calcul | Objectif Cible |
| :--- | :--- | :--- | :--- |
| **Context Recall@K** | Proportion des chunks de vérité terrain présents dans le Top-K Qdrant | Ragas / Script Custom | $\ge 90\%$ ($K=5$) |
| **MRR (Mean Reciprocal Rank)** | Position inverse moyenne du premier chunk pertinent après Reranker | Scikit-learn / Custom | $\ge 0.85$ |
| **Faithfulness / Grounding** | Ratio des affirmations de la réponse étayées par le contexte extrait | Ragas (`faithfulness`) | $\ge 95\%$ |
| **Citation Precision** | Nombre de citations valides et exactes / Total citations émises | Script unitaire parsing | $\ge 90\%$ |
| **RBAC Leakage Rate** | Nombre d'accès trans-groupes réussis / Total requêtes adverses | Assertion de test | **Strictement $0.0\%$** |
| **Latence P95** | Temps d'exécution total du pipeline (hors interruption HITL) | MLflow Metrics | $\le 15.0$ s |

---

## 2. Méthodologie de Fine-Tuning du Reranker (BGE-Reranker-v2-m3)

### 2.1 Justification du Fine-Tuning
Le modèle `BGE-Reranker-v2-m3` générique est performant sur du texte généraliste mais tend à sous-pondérer les numéros de modèles d'équipements (`401A` vs `401B`), les tolérances métriques (ex. `0.05 mm`) et les codes d'alarmes industrielles (`E-104`). Le fine-tuning permet de spécialiser le croisement lexical/sémantique sur la maintenance.

### 2.2 Format du Jeu d'Entraînement (Triplets d'Apprentissage)
Le jeu de données est constitué de triplets :
$$\mathcal{D}_{\text{train}} = \left\{ (q_i, p_i^+, \{p_{i,j}^-\}_{j=1}^M) \right\}$$
- $q_i$ : Requête technique (ex. « Procédure de remplacement de la garniture à grain tournant »).
- $p_i^+$ : Passage positif issu du bon paragraphe du manuel.
- $p_{i,j}^-$ : Passages négatifs difficiles (*Hard Negatives*), sélectionnés parmi les résultats de recherche Qdrant du même document mais traitant d'un autre composant (ex. roulement ou moteur).

### 2.3 Fonction de Perte et Hyperparamètres Cibles
- **Fonction de perte :** *MarginMSE* (distillation des scores croisés) ou *InfoNCE Loss* (Contrastive Learning avec Cross-Entropy multi-classes sur les négatifs durs).
- **Batch size effectif :** 32 (avec Gradient Accumulation sur GPU 24 Go).
- **Learning rate :** $2 \times 10^{-5}$ avec décroissance linéaire (*Linear Warmup* sur 10% des pas).
- **Époques :** 3 à 5 époques maximum pour prévenir l'oubli catastrophique (*Catastrophic Forgetting*) sur le français général.
- **Tracking des expériences :** Chaque run est enregistré dans **MLflow** avec les courbes de validation loss et MRR sur le split de test.

---

## 3. Architecture d'Observabilité et Traçabilité (MLflow Tracing)

L'intégration de MLflow s'effectue sans impacter les exigences de confidentialité définies dans le document 04.

```mermaid
flowchart TD
    REQ[Requête entrante] --> TRACE_START["Démarrage Span MLflow\n(session_id, user_hash, equipment_id)"]
    TRACE_START --> SPAN_EMBED["Span Embedding\n(latency_ms, vector_dim)"]
    SPAN_EMBED --> SPAN_QDRANT["Span Vector Search\n(top_k, rbac_filter_applied, latency_ms)"]
    SPAN_QDRANT --> SPAN_RERANK["Span Reranker\n(input_chunks_count, top_scores, latency_ms)"]
    SPAN_RERANK --> SPAN_VLM["Span VLM Inference\n(prompt_tokens, completion_tokens, tpot_ms)"]
    SPAN_VLM --> SPAN_HITL["Span Human Approval\n(token_status, latency_wait_ms)"]
    SPAN_HITL --> TRACE_END["Enregistrement Run MLflow\n(Succès / Échec / Budget flags)"]

    style TRACE_START fill:#e1f5fe,stroke:#0288d1
    style TRACE_END fill:#e8f8f5,stroke:#26a69a
```

> **Contrôle d'intégrité des logs :**
> Un middleware d'interception vérifie qu'aucun objet transmis à `mlflow.log_metric()` ou `mlflow.log_param()` ne contient les clés `prompt_raw`, `image_base64` ou `document_text`.

