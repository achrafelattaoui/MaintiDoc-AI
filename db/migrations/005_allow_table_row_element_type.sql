-- Allow 'table_row' and 'evaluation_material' element types in text_chunks
ALTER TABLE text_chunks DROP CONSTRAINT IF EXISTS text_chunks_element_type_check;
ALTER TABLE text_chunks ADD CONSTRAINT text_chunks_element_type_check
    CHECK (element_type IN ('paragraph', 'table', 'section', 'table_row', 'evaluation_material'));
