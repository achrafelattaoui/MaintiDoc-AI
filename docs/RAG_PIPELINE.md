# Pipeline RAG Hybride (`app/rag/`)

## Flux de recherche (`HybridRrfSearcher`, `app/rag/search.py`)
1. **Canal Dense (BGE-M3, 1024-d) :** Similarité cosinus via pgvector (`text_chunks`).
2. **Canal Lexical (PostgreSQL FTS) :** `plainto_tsquery('french', ...)` + normalisation accents/casse + correspondance exacte des codes techniques (`AL-01`, `DIAG-FC-01`).
3. **Canal Visuel (CLIP ViT-B/32, 512-d) :** Recherche sur `image_items` (requête texte ou image).
4. **Fusion RRF pondérée :** Reciprocal Rank Fusion combinant les rangs des 3 canaux, filtrée en amont par `access_groups && user_groups`.
5. **Reranking optionnel (`app/rag/reranker.py`) :** Désactivé par défaut (`RERANK_ENABLED=false`) pour préserver la latence CPU ; activable via configuration.
6. **Vérification des citations (`app/rag/citations.py`) :** Recoupement lexical (seuil de chevauchement `0.25`) et suppression des citations non soutenues avant renvoi à l'utilisateur.
