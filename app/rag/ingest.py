"""Document ingestion module: PyMuPDF parsing, table extraction, figure storage, and OCR."""

from __future__ import annotations

import hashlib
import io
import json
import re
from pathlib import Path
from typing import Any

import pymupdf
from PIL import Image

from app.core.config import get_settings

EXTRACTION_CONFIG: dict[str, Any] = {
    "extraction_version": "2.3.0",
    "min_image_width": 120,
    "min_image_height": 85,
    "decorative_aspect_ratio_threshold": 3.0,
    "filter_cover_page_banner": True,
    "exclude_evaluation_material": True,
}


def clean_table_cell(cell_str: str) -> str:
    """Normalize cell text: reassemble broken hyphenated codes and restore inter-word spacing."""
    if not cell_str:
        return ""
    # Reassemble hyphenated tokens split across lines (e.g., 'AL01\n-' -> 'AL-01', 'INC104\n-' -> 'INC-104')
    text = re.sub(r"([A-Za-z]+)(\d+)\s*\n\s*-\s*", r"\1-\2", cell_str)
    text = re.sub(r"([A-Za-z]+)\s*\n\s*-\s*(\d+)", r"\1-\2", text)
    # Restore spacing at lower-to-upper word transitions (e.g., 'CheminFCdegrade' -> 'Chemin FC degrade')
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
    # Collapse newlines and repeated spaces
    text = re.sub(r"\s*\n\s*", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def compute_ingest_config_hash(extra_params: dict[str, Any] | None = None) -> str:
    """Compute deterministic SHA-256 hash of ingestion configuration parameters."""
    cfg = dict(EXTRACTION_CONFIG)
    if extra_params:
        cfg.update(extra_params)
    serialized = json.dumps(cfg, sort_keys=True)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def compute_sha256(data: bytes) -> str:
    """Compute SHA-256 hex digest of raw binary data."""
    return hashlib.sha256(data).hexdigest()


class DocumentExtractor:
    """Extracts text, structured tables, and visual schemas from PDF manuals."""

    def __init__(self, images_dir: Path | str | None = None) -> None:
        self.settings = get_settings()
        self.images_dir = Path(images_dir or self.settings.images_path)
        self.images_dir.mkdir(parents=True, exist_ok=True)

    def extract_document(
        self,
        pdf_path: Path | str,
        document_id: str,
        title: str,
        version: str,
        equipment_family: str,
        access_groups: list[str],
        license_name: str = "CC-BY-4.0",
    ) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
        """Extract document record, text chunks, and image items from a PDF manual."""
        path = Path(pdf_path)
        if not path.is_file():
            raise FileNotFoundError(f"PDF file does not exist: {path}")

        raw_bytes = path.read_bytes()
        content_hash = compute_sha256(raw_bytes)
        config_hash = compute_ingest_config_hash()

        doc_record = {
            "document_id": document_id,
            "title": title,
            "version": version,
            "equipment_family": equipment_family,
            "content_hash": content_hash,
            "access_groups": access_groups,
            "license": license_name,
            "ingest_config_hash": config_hash,
        }

        doc = pymupdf.open(stream=raw_bytes, filetype="pdf")
        text_chunks: list[dict[str, Any]] = []
        image_items: list[dict[str, Any]] = []

        try:
            for page_idx, page in enumerate(doc):
                page_num = page_idx + 1

                # 1. Text extraction
                page_text = page.get_text("text", sort=True).strip()
                if not page_text:
                    # Attempt lightweight OCR fallback if page has no selectable text
                    page_text = self._attempt_ocr(page)

                if page_text:
                    eval_match = re.search(
                        r"\b\d*\.?\s*Jeu de questions pour le RAG multimodal",
                        page_text,
                        re.IGNORECASE,
                    )
                    if eval_match:
                        kept_text = page_text[:eval_match.start()].strip()
                        eval_text = page_text[eval_match.start():].strip()
                        if kept_text:
                            text_chunks.append(
                                {
                                    "document_id": document_id,
                                    "page": page_num,
                                    "element_id": f"page_{page_num:02d}_text",
                                    "element_type": "paragraph",
                                    "content": kept_text,
                                    "metadata": {
                                        "source": path.name,
                                        "char_count": len(kept_text),
                                        "element_prefix": f"P{page_num:02d}-TEXT",
                                    },
                                }
                            )
                        if eval_text:
                            text_chunks.append(
                                {
                                    "document_id": document_id,
                                    "page": page_num,
                                    "element_id": f"page_{page_num:02d}_eval_material",
                                    "element_type": "evaluation_material",
                                    "content": eval_text,
                                    "metadata": {
                                        "source": path.name,
                                        "char_count": len(eval_text),
                                        "element_prefix": f"P{page_num:02d}-EVAL",
                                    },
                                }
                            )
                    else:
                        # Exclude blank / header-only placeholder pages (such as Page 8)
                        lines = [line.strip() for line in page_text.splitlines() if line.strip()]
                        is_header_only = (
                            len(lines) <= 2
                            and all(
                                any(w in line_str.lower() for w in ["maintidoc", "page", "manuel", "san-man"])
                                for line_str in lines
                            )
                        )
                        if not is_header_only:
                            text_chunks.append(
                                {
                                    "document_id": document_id,
                                    "page": page_num,
                                    "element_id": f"page_{page_num:02d}_text",
                                    "element_type": "paragraph",
                                    "content": page_text,
                                    "metadata": {
                                        "source": path.name,
                                        "char_count": len(page_text),
                                        "element_prefix": f"P{page_num:02d}-TEXT",
                                    },
                                }
                            )

                # 2. Table extraction: full table + individual table rows (element_type="table_row")
                try:
                    found_tables = page.find_tables()
                    for t_idx, table in enumerate(found_tables.tables, 1):
                        extracted_rows = table.extract()
                        clean_rows = [
                            [clean_table_cell(str(cell or "")) for cell in row]
                            for row in extracted_rows
                            if any(str(cell or "").strip() for cell in row)
                        ]
                        if not clean_rows:
                            continue

                        table_text = "\n".join(" | ".join(row) for row in clean_rows)
                        is_eval_table = any(
                            "Jeu de questions" in cell
                            or "Source attendue" in cell
                            or "Sourceattendue" in cell
                            or ("Q01" in cell and "Q02" in str(clean_rows))
                            for row in clean_rows
                            for cell in row
                        )
                        el_type = "evaluation_material" if is_eval_table else "table"
                        el_id = (
                            f"p{page_num:02d}_eval_table_{t_idx:02d}"
                            if is_eval_table
                            else f"p{page_num:02d}_table_{t_idx:02d}"
                        )
                        text_chunks.append(
                            {
                                "document_id": document_id,
                                "page": page_num,
                                "element_id": el_id,
                                "element_type": el_type,
                                "content": table_text,
                                "metadata": {
                                    "rows_count": len(clean_rows),
                                    "cols_count": len(clean_rows[0]) if clean_rows else 0,
                                    "element_prefix": (
                                        f"P{page_num:02d}-EVAL{t_idx:02d}"
                                        if is_eval_table
                                        else f"P{page_num:02d}-TAB{t_idx:02d}"
                                    ),
                                },
                            }
                        )

                        # Individual row chunks with table header included
                        if not is_eval_table and len(clean_rows) > 1:
                            header_str = " | ".join(clean_rows[0])
                            for r_idx, row in enumerate(clean_rows[1:], 1):
                                row_str = " | ".join(row)
                                row_content = f"{header_str}\n{row_str}"
                                row_id = f"p{page_num:02d}_table_{t_idx:02d}_row_{r_idx:02d}"
                                text_chunks.append(
                                    {
                                        "document_id": document_id,
                                        "page": page_num,
                                        "element_id": row_id,
                                        "element_type": "table_row",
                                        "content": row_content,
                                        "metadata": {
                                            "table_element_id": el_id,
                                            "row_index": r_idx,
                                            "element_prefix": f"P{page_num:02d}-ROW{t_idx:02d}-{r_idx:02d}",
                                        },
                                    }
                                )
                except Exception:
                    pass  # Non-critical if table detector is not applicable

                # 3. Figure / Image extraction
                seen_xrefs = set()
                page_images = page.get_images(full=True)
                for img_idx, info in enumerate(page_images, 1):
                    xref = info[0]
                    if xref in seen_xrefs:
                        continue
                    seen_xrefs.add(xref)

                    try:
                        img_payload = doc.extract_image(xref)
                        if not img_payload:
                            continue

                        raw_img_bytes = img_payload["image"]
                        im = Image.open(io.BytesIO(raw_img_bytes)).convert("RGB")

                        # Filter out icons and small decorative elements
                        if im.width < 120 or im.height < 85:
                            continue

                        # Detect potential figure tags in page text (e.g. FIG-01)
                        figure_id = self._detect_figure_id(page_text, img_idx)

                        # Flag decorative elements (e.g. cover page banner, logo, divider)
                        is_decorative = (page_num == 1 and not figure_id) or (
                            not figure_id and (im.width / max(im.height, 1) > 3.0)
                        )

                        element_id = f"p{page_num:02d}_image_{img_idx:02d}"
                        filename = f"{document_id}_{element_id}.png"
                        out_path = self.images_dir / filename

                        # Save image to persistent storage
                        buffer = io.BytesIO()
                        im.save(buffer, format="PNG")
                        png_bytes = buffer.getvalue()
                        out_path.write_bytes(png_bytes)

                        if is_decorative:
                            element_type = "decorative"
                        elif figure_id:
                            element_type = "figure"
                        else:
                            element_type = "page_image"

                        image_items.append(
                            {
                                "document_id": document_id,
                                "page": page_num,
                                "element_id": element_id,
                                "element_type": element_type,
                                "image_path": str(out_path).replace("\\", "/"),
                                "ocr_text": "",
                                "image_bytes": png_bytes,
                                "metadata": {
                                    "figure_id": figure_id,
                                    "is_decorative": is_decorative,
                                    "width": im.width,
                                    "height": im.height,
                                    "xref": xref,
                                    "element_prefix": f"P{page_num:02d}-IMG{img_idx:02d}",
                                },
                            }
                        )
                    except Exception:
                        continue
        finally:
            doc.close()

        return doc_record, text_chunks, image_items

    def _detect_figure_id(self, page_text: str, fallback_index: int) -> str | None:
        """Heuristic to extract figure reference (FIG-xx) mentioned in surrounding text."""
        match = re.search(r"\b(FIG-\d{2,3})\b", page_text, re.IGNORECASE)
        if match:
            return match.group(1).upper()
        return None

    def _attempt_ocr(self, page: pymupdf.Page) -> str:
        """Attempt local OCR if page contains raster scanned text."""
        try:
            pix = page.get_pixmap()
            img = Image.open(io.BytesIO(pix.tobytes("png")))
            import pytesseract
            return pytesseract.image_to_string(img, lang="fra+eng").strip()
        except Exception:
            return ""
