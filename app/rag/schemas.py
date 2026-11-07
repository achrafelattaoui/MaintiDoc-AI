"""Pydantic schemas and data contracts for ingestion and indexing."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class DocumentMetadata(BaseModel):
    """Raw metadata record from metadata.csv."""

    document_id: str
    titre: str
    famille: Literal["pompes", "compresseurs"]
    modele: str
    version: str
    type_doc: str
    langue: str = "fr"
    licence: str
    groupes_acces: str


class ExtractedFigure(BaseModel):
    """Figure or schema extracted from a PDF page."""

    document_id: str
    page_number: int
    figure_id: str
    caption: str = ""
    image_bytes: bytes = Field(repr=False)
    content_type: str = "image/png"
    minio_object_key: str | None = None


class DocumentChunk(BaseModel):
    """Textual chunk with full traceability metadata for vector indexing."""

    chunk_id: str
    document_id: str
    famille: Literal["pompes", "compresseurs"]
    modele: str
    version: str
    page_number: int
    chunk_index: int
    text_content: str
    access_groups: list[str]
    licence: str
    is_figure: bool = False
    figure_id: str | None = None
    minio_object_key: str | None = None


class IngestionSummary(BaseModel):
    """Summary report of an ingestion run."""

    documents_processed: int = 0
    pages_processed: int = 0
    text_chunks_created: int = 0
    figures_extracted: int = 0
    errors: list[str] = Field(default_factory=list)

