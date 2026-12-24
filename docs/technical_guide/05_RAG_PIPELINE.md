# 05 — Pipeline RAG Hybride et Citations

### A. Présentation
- **Objectif :** Retrouver avec précision les passages textuels et images techniques pertinents dans PostgreSQL/pgvector, les fusionner via RRF pondéré, construire un contexte ordonné et vérifier chaque citation générée.
- **Rôle dans MaintiDoc AI :** Ancrer chaque réponse dans les manuels industriels autorisés (aucune connaissance externe).
- **Technologies utilisées :** BGE-M3 (`1024`-d), CLIP ViT-B/32 (`512`-d), PostgreSQL Full-Text Search (`tsvector`/`tsquery` + `unaccent`), RRF pondéré, BGE-Reranker-v2-m3 (optionnel, `RERANK_ENABLED=false` par défaut).

### B. Arborescence
- `app/rag/ingest.py`
- `app/rag/embeddings.py`
- `app/rag/store.py`
- `app/rag/search.py`
- `app/rag/reranker.py`
- `app/rag/citations.py`

### C. Tableau des fichiers
| Fichier | Fonction principale | Classes/fonctions importantes | Importance |
|---|---|---|---|
| `app/rag/embeddings.py` | Embedders texte BGE-M3 & image CLIP | `BgeM3TextEmbedder`, `ClipVisualEmbedder`, `resolve_huggingface_revision` | Critique |
| `app/rag/store.py` | Requêtes SQL denses & lexicales avec RBAC | `PgVectorStore` (`search_text_chunks`, `search_text_lexical`, `search_image_items`) | Critique |
| `app/rag/search.py` | Fusion RRF pondérée & construction de preuves | `HybridRrfSearcher`, `compute_rrf_weighted` | Critique |
| `app/rag/reranker.py` | Reranking cross-encoder optionnel | `BgeReranker`, `MockReranker`, `get_reranker` | Élevée |
| `app/rag/citations.py` | Extraction et vérification des citations (seuil `0,25`) | `LexicalOverlapEvaluator`, `parse_citations_from_text`, `validate_citations` | Critique |

### D. Explication du fonctionnement (Étapes 1 à 14)
1. **Importation & Extraction (1–4) :** `DocumentExtractor.extract_document()` (`app/rag/ingest.py`) extrait texte, tableaux (`table_row` avec en-têtes) et images via PyMuPDF (OCR fallback si besoin).
2. **Embeddings (5) :** `BgeM3TextEmbedder` (1024-d) et `ClipVisualEmbedder` (512-d).
3. **Stockage (6) :** `PgVectorStore.upsert_document()` insère dans `documents`, `text_chunks`, `image_items`.
4. **Recherche vectorielle & lexicale (7–8) :** `search_text_chunks()` (distance cosinus `<=>`), `search_text_lexical()` (FTS sans accents/casse + boost correspondance exacte des codes `AL-01`, `DIAG-FC-01`), `search_image_items()` (CLIP), tous filtrés par `access_groups && user_groups`.
5. **Fusion RRF & Reranking (9–10) :** `compute_rrf_weighted()` fusionne les rangs ($\sum \frac{w}{k + r}$), puis `BgeReranker` réordonne si `RERANK_ENABLED=true`.
6. **Contexte, LLM & Citations (11–14) :** `build_evidence()` prépare les `EvidenceEntry` triées par pertinence ; `OllamaClient` génère la réponse ; `validate_citations()` vérifie le chevauchement lexical (`>= 0,25`).

### E. Relations entre fichiers
`AgentNodes.retrieve` (`nodes.py`) -> `HybridRrfSearcher.search` (`search.py`) -> `[embeddings.py, store.py, reranker.py]` -> `EvidenceEntry` -> `build_answer` -> `validate_citations` (`citations.py`).

### F. Flux de données
Requête texte (+ image optionnelle) → Vecteur BGE-M3 + TSQuery + Vecteur CLIP → Top-K SQL filtré RBAC → Fusion RRF → Contexte LLM → Réponse + `[E1]` → `validate_citations` → `CitationItem[]`.

### G. Comment retrouver une fonction
- Fusion RRF : `compute_rrf_weighted` dans [app/rag/search.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/rag/search.py#L21).
- Recherche SQL hybride : `search_text_lexical` dans [app/rag/store.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/rag/store.py#L372).
- Vérification citation : `LexicalOverlapEvaluator.evaluate_support` dans [app/rag/citations.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/rag/citations.py#L86).

### H. Comment tester cette partie
```powershell
.venv\Scripts\python.exe -m pytest tests\test_hybrid_and_reranker.py tests\test_vector_store.py -q
```

### I. Questions possibles du professeur
1. **Pourquoi combiner recherche dense (BGE-M3) et lexicale (FTS) ?** Le dense capture la sémantique, tandis que le lexical + boost exact capture les codes techniques (`AL-01`, `DIAG-FC-01`, `B03`).
2. **Comment fonctionne la fusion RRF ?** `compute_rrf_weighted` attribue à chaque document le score $\sum \frac{w_i}{k + \text{rang}_i}$, indépendant des échelles de scores bruts.
3. **Où est appliqué le contrôle d'accès documentaire ?** Directement dans les clauses `WHERE` SQL (`access_groups && %s`) de `PgVectorStore` : un document non autorisé n'atteint jamais le LLM.
4. **Pourquoi `RERANK_ENABLED=false` par défaut ?** Sur CPU, `BGE-Reranker-v2-m3` ajoutait ~20–98 s de latence ; il reste activable par configuration.
5. **Comment gérez-vous les accents dans la recherche ?** Normalisation sans accent et insensible à la casse (`unaccent` / normalisation Python) car le PDF source n'a pas toujours d'accents.
6. **Comment sont traités les tableaux du PDF ?** Extraits en `table_row` avec répétition de l'en-tête de tableau pour préserver le contexte de chaque ligne.
7. **Que vérifie `LexicalOverlapEvaluator` ?** Que la phrase générée partage au moins `25 %` (`0,25`) des tokens significatifs de l'extrait cité.
8. **Comment sont gérées les images techniques ?** Indexées par `ClipVisualEmbedder` (`512`-d) dans `image_items` et recherchées par similarité texte-image ou image-image.
9. **Que se passe-t-il si aucun document autorisé ne correspond ?** `HybridRrfSearcher` retourne une liste vide et l'agent s'abstient (`abstained`).
10. **Où se trouve la gestion des révisions Hugging Face hors ligne ?** `resolve_huggingface_revision()` dans [app/rag/embeddings.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/rag/embeddings.py#L20).
