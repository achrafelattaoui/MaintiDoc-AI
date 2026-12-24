# Préparation des Données (`app/rag/ingest.py`)

## Pipeline d'extraction
1. **Source :** Manuels PDF techniques (corpus actif : `SAN-MAN-001` révision `1.1`, 9 pages, équipement `SAN-LAB-2000` ; `data/raw/` contient également `PUMP-CENTRIF-001.pdf` et `COMP-SCREW-002.pdf`).
2. **Extraction texte & tableaux :** `DocumentExtractor` (`app/rag/ingest.py`) utilise **PyMuPDF** (`pymupdf`) avec repli OCR (`_attempt_ocr`) si la page ne contient pas de texte sélectionnable. Les cellules de tableaux sont normalisées via `clean_table_cell()`.
3. **Extraction d'images :** Filtrage des bannières décoratives (`min_image_width=120`, `min_image_height=85`, ratio d'aspect max `3.0`) et sauvegarde dans `data/processed/images/`.
4. **Exclusion des fuites d'évaluation :** Les sections de jeu de questions embarquées dans le PDF (`Jeu de questions pour le RAG multimodal`) sont exclues de l'index de production (`exclude_evaluation_material=True`).
5. **Embeddings & Stockage :** `scripts/ingest_corpus.py` génère les vecteurs **BGE-M3** (1024-d) et **CLIP ViT-B/32** (512-d) et les insère de manière idempotente dans PostgreSQL (`documents`, `text_chunks`, `image_items`) via `content_hash` + `ingest_config_hash`.
