-- Migration 001: Initial schema for MaintiDoc PGVector storage
CREATE EXTENSION IF NOT EXISTS vector;

-- Documents registry and governance
CREATE TABLE IF NOT EXISTS documents (
    document_id VARCHAR(64) PRIMARY KEY,
    title VARCHAR(255) NOT NULL,
    version VARCHAR(32) NOT NULL,
    equipment_family VARCHAR(64) NOT NULL,
    content_hash VARCHAR(64) NOT NULL,
    access_groups TEXT[] NOT NULL,
    license VARCHAR(64),
    ingested_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_documents_access_groups ON documents USING GIN(access_groups);
CREATE INDEX IF NOT EXISTS idx_documents_content_hash ON documents(content_hash);

-- Text chunks & tables
CREATE TABLE IF NOT EXISTS text_chunks (
    id BIGSERIAL PRIMARY KEY,
    document_id VARCHAR(64) NOT NULL REFERENCES documents(document_id) ON DELETE CASCADE,
    page INT NOT NULL,
    element_id VARCHAR(64) NOT NULL,
    element_type VARCHAR(32) NOT NULL CHECK (element_type IN ('paragraph', 'table', 'section')),
    content TEXT NOT NULL,
    embedding vector(1024),
    metadata JSONB DEFAULT '{}'::jsonb
);

CREATE INDEX IF NOT EXISTS idx_text_chunks_embedding ON text_chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS idx_text_chunks_doc_page ON text_chunks (document_id, page);
CREATE INDEX IF NOT EXISTS idx_text_chunks_doc_element ON text_chunks (document_id, element_id);

-- Image items (figures, diagrams, schemas)
CREATE TABLE IF NOT EXISTS image_items (
    id BIGSERIAL PRIMARY KEY,
    document_id VARCHAR(64) NOT NULL REFERENCES documents(document_id) ON DELETE CASCADE,
    page INT NOT NULL,
    element_id VARCHAR(64) NOT NULL,
    element_type VARCHAR(32) NOT NULL CHECK (element_type IN ('figure', 'diagram', 'page_image')),
    image_path VARCHAR(512) NOT NULL,
    ocr_text TEXT,
    embedding vector(512),
    metadata JSONB DEFAULT '{}'::jsonb
);

CREATE INDEX IF NOT EXISTS idx_image_items_embedding ON image_items USING hnsw (embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS idx_image_items_doc_page ON image_items (document_id, page);
CREATE INDEX IF NOT EXISTS idx_image_items_doc_element ON image_items (document_id, element_id);

