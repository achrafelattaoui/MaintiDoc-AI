# Gouvernance des Données

## Traçabilité et Versionnement
- **Empreinte documentaire :** Chaque document ingéré possède un `content_hash` (SHA-256 du binaire PDF) et un `ingest_config_hash` (SHA-256 de `EXTRACTION_CONFIG` dans `app/rag/ingest.py`).
- **Modèles tracés :** Les colonnes `embedding_text_model`, `embedding_text_version`, `embedding_visual_model`, `embedding_visual_version` (migration `004_track_embedding_models.sql`) garantissent la reproductibilité de l'index.
- **RBAC documentaire :** Chaque document, chunk et image porte `access_groups` (`text[]`), filtré au niveau SQL (`access_groups && %s::text[]`) avant toute transmission au LLM.

## Séparation Train / Val / Test (`eval/gold_v2.jsonl`)
- **Total :** 115 scénarios (`72` train, `23` val, `20` test), dont 112 vérifiés et 3 marqués `needs_human_review`.
- **Règle d'isolation :** Le split `test` est strictement réservé à l'évaluation finale (Phase 6) et n'est jamais utilisé pour ajuster les seuils ou paramètres du reranker.
- **Validation automatique :** `eval/validate_gold.py` vérifie le schéma JSONL, l'unicité des `question_id`, la présence des images référencées et les doublons.
