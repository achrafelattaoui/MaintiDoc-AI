-- Migration 004: Track embedding model names, exact HuggingFace revision SHAs, and ingest config hash
-- Documents with NULL values in these columns are marked as OBSOLETE and require full re-ingestion

ALTER TABLE documents
    ADD COLUMN IF NOT EXISTS embedding_text_model TEXT,
    ADD COLUMN IF NOT EXISTS embedding_text_version TEXT,
    ADD COLUMN IF NOT EXISTS embedding_visual_model TEXT,
    ADD COLUMN IF NOT EXISTS embedding_visual_version TEXT,
    ADD COLUMN IF NOT EXISTS ingest_config_hash TEXT;

-- Index to quickly verify model consistency on retrieval
CREATE INDEX IF NOT EXISTS idx_documents_embedding_models
    ON documents (embedding_text_model, embedding_visual_model);

