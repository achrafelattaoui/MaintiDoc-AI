-- Migration 003: Full-Text Search (lexical channel) for hybrid retrieval
-- Adds French stemmer and simple (verbatim) dictionary columns with GIN indexes

ALTER TABLE text_chunks
    ADD COLUMN IF NOT EXISTS tsv_fr tsvector
    GENERATED ALWAYS AS (to_tsvector('french', content)) STORED;

ALTER TABLE text_chunks
    ADD COLUMN IF NOT EXISTS tsv_simple tsvector
    GENERATED ALWAYS AS (to_tsvector('simple', content)) STORED;

CREATE INDEX IF NOT EXISTS idx_text_chunks_tsv_fr
    ON text_chunks USING GIN(tsv_fr);

CREATE INDEX IF NOT EXISTS idx_text_chunks_tsv_simple
    ON text_chunks USING GIN(tsv_simple);
