"""Document ingestion pipeline using PyMuPDF (fitz) for text and figures extraction."""

from __future__ import annotations

import re
from pathlib import Path

import fitz  # PyMuPDF

from app.rag.schemas import DocumentChunk, DocumentMetadata, ExtractedFigure


def clean_text(text: str) -> str:
    """Normalize whitespace and remove excessive line breaks."""
    text = re.sub(r"\r\n", "\n", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def chunk_text(
    text: str,
    max_chars: int = 1500,
    overlap_chars: int = 200,
) -> list[str]:
    """Split text into overlapping character chunks preserving paragraph boundaries."""
    if not text:
        return []

    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    chunks: list[str] = []
    current_chunk: list[str] = []
    current_length = 0

    for para in paragraphs:
        para_len = len(para)
        if current_length + para_len > max_chars and current_chunk:
            combined = "\n\n".join(current_chunk)
            chunks.append(combined)

            # Keep tail for overlap if possible
            if overlap_chars > 0 and len(combined) > overlap_chars:
                overlap_text = combined[-overlap_chars:]
                current_chunk = [overlap_text, para]
                current_length = len(overlap_text) + para_len + 2
            else:
                current_chunk = [para]
                current_length = para_len
        else:
            current_chunk.append(para)
            current_length += para_len + 2

    if current_chunk:
        chunks.append("\n\n".join(current_chunk))

    return chunks


class DocumentIngestionPipeline:
    """Extracts text, tables and figures from technical PDF manuals."""

    def __init__(self, max_chunk_chars: int = 1500, overlap_chars: int = 200) -> None:
        self.max_chunk_chars = max_chunk_chars
        self.overlap_chars = overlap_chars

    def parse_pdf(
        self,
        pdf_path: Path | str,
        meta: DocumentMetadata,
    ) -> tuple[list[DocumentChunk], list[ExtractedFigure]]:
        """Process a single PDF document and return its chunks and extracted figures."""
        file_path = Path(pdf_path)
        if not file_path.is_file():
            raise FileNotFoundError(f"PDF file does not exist: {file_path}")

        doc = fitz.open(file_path)
        chunks: list[DocumentChunk] = []
        figures: list[ExtractedFigure] = []

        access_groups = [
            g.strip()
            for g in meta.groupes_acces.replace(";", ",").split(",")
            if g.strip()
        ]

        try:
            for page_idx in range(len(doc)):
                page_num = page_idx + 1
                page = doc[page_idx]

                # 1. Extract text and create text chunks
                raw_text = page.get_text("text")
                normalized_text = clean_text(raw_text)

                if normalized_text:
                    page_chunks = chunk_text(
                        normalized_text,
                        max_chars=self.max_chunk_chars,
                        overlap_chars=self.overlap_chars,
                    )
                    for c_idx, chunk_str in enumerate(page_chunks):
                        chunk_id = f"{meta.document_id}_p{page_num}_c{c_idx + 1}"
                        chunks.append(
                            DocumentChunk(
                                chunk_id=chunk_id,
                                document_id=meta.document_id,
                                famille=meta.famille,
                                modele=meta.modele,
                                version=meta.version,
                                page_number=page_num,
                                chunk_index=c_idx + 1,
                                text_content=chunk_str,
                                access_groups=access_groups,
                                licence=meta.licence,
                                is_figure=False,
                            )
                        )

                # 2. Extract embedded raster images / figures
                image_list = page.get_images(full=True)
                for img_idx, img_info in enumerate(image_list):
                    xref = img_info[0]
                    base_image = doc.extract_image(xref)
                    image_bytes = base_image.get("image", b"")
                    image_ext = base_image.get("ext", "png")

                    if len(image_bytes) < 1024:
                        # Skip tiny icons / decorative artifacts
                        continue

                    fig_id = f"FIG-{page_num}-{img_idx + 1}"
                    figure = ExtractedFigure(
                        document_id=meta.document_id,
                        page_number=page_num,
                        figure_id=fig_id,
                        caption=f"Figure {fig_id} issue de {meta.titre} (page {page_num})",
                        image_bytes=image_bytes,
                        content_type=f"image/{image_ext}",
                    )
                    figures.append(figure)

                    # Also create a figure chunk referencing the visual element
                    chunks.append(
                        DocumentChunk(
                            chunk_id=f"{meta.document_id}_p{page_num}_{fig_id.lower()}",
                            document_id=meta.document_id,
                            famille=meta.famille,
                            modele=meta.modele,
                            version=meta.version,
                            page_number=page_num,
                            chunk_index=900 + img_idx,
                            text_content=figure.caption,
                            access_groups=access_groups,
                            licence=meta.licence,
                            is_figure=True,
                            figure_id=fig_id,
                        )
                    )
        finally:
            doc.close()

        return chunks, figures

