-- Migration 002: Denormalize access_groups into text_chunks and image_items
-- Enables fast RBAC filtering directly on chunk/image indexes without JOIN on documents

ALTER TABLE text_chunks
    ADD COLUMN IF NOT EXISTS access_groups TEXT[];

ALTER TABLE image_items
    ADD COLUMN IF NOT EXISTS access_groups TEXT[];

-- Backfill access_groups from parent documents for any existing rows
UPDATE text_chunks c
SET access_groups = d.access_groups
FROM documents d
WHERE c.document_id = d.document_id AND c.access_groups IS NULL;

UPDATE image_items i
SET access_groups = d.access_groups
FROM documents d
WHERE i.document_id = d.document_id AND i.access_groups IS NULL;

-- Default fallback for orphan records if any
UPDATE text_chunks SET access_groups = ARRAY['responsables'] WHERE access_groups IS NULL;
UPDATE image_items SET access_groups = ARRAY['responsables'] WHERE access_groups IS NULL;

ALTER TABLE text_chunks ALTER COLUMN access_groups SET NOT NULL;
ALTER TABLE image_items ALTER COLUMN access_groups SET NOT NULL;

-- Allow 'decorative' element_type for images (e.g. banners, logos excluded from visual search)
ALTER TABLE image_items DROP CONSTRAINT IF EXISTS image_items_element_type_check;
ALTER TABLE image_items
    ADD CONSTRAINT image_items_element_type_check
    CHECK (element_type IN ('figure', 'diagram', 'page_image', 'decorative'));

-- GIN indexes for fast array overlap operations (&&)
CREATE INDEX IF NOT EXISTS idx_text_chunks_access_groups
    ON text_chunks USING GIN(access_groups);

CREATE INDEX IF NOT EXISTS idx_image_items_access_groups
    ON image_items USING GIN(access_groups);
