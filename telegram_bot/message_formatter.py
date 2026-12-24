"""Response formatting and 4096-char smart splitting for Telegram."""

from __future__ import annotations

from telegram_bot.api_client import RagQueryResult

TELEGRAM_MAX_MESSAGE_LENGTH = 4096


def format_citations(citations: list[dict]) -> list[str]:
    """Format backend citations without inventing any missing metadata."""
    lines: list[str] = []
    seen: set[tuple] = set()
    for cit in citations:
        if not isinstance(cit, dict):
            continue
        doc = str(cit.get("document_id") or "").strip()
        page = cit.get("page")
        elem = str(cit.get("element_id") or "").strip()
        key = (doc, page, elem)
        if key in seen or not (doc or page is not None or elem):
            continue
        seen.add(key)

        parts: list[str] = []
        if doc:
            parts.append(doc)
        if page is not None:
            parts.append(f"Page {page}")
        if elem:
            parts.append(elem)
        lines.append("- " + " — ".join(parts))
    return lines


def format_rag_response(result: RagQueryResult) -> str:
    """Format MaintiDoc API answer and citations in clean plain text safe for Telegram."""
    sections: list[str] = []

    if result.status == "abstained":
        sections.append("MaintiDoc AI (Refus / Hors périmètre) :\n" + result.answer)
    elif result.status == "needs_clarification":
        text = result.clarification_question or result.answer
        sections.append("MaintiDoc AI (Clarification requise) :\n" + text)
    else:
        sections.append("MaintiDoc AI :\n" + result.answer)

    citation_lines = format_citations(result.citations)
    if citation_lines:
        sections.append("Sources :\n" + "\n".join(citation_lines))

    return "\n\n".join(sections).strip()


def split_message(text: str, max_length: int = TELEGRAM_MAX_MESSAGE_LENGTH) -> list[str]:
    """Split text into chunks <= max_length without breaking words or citation lines."""
    content = (text or "").strip()
    if not content:
        return []
    if len(content) <= max_length:
        return [content]

    chunks: list[str] = []
    current = ""

    for paragraph in content.split("\n\n"):
        candidate = f"{current}\n\n{paragraph}".strip() if current else paragraph
        if len(candidate) <= max_length:
            current = candidate
            continue

        if current:
            chunks.append(current)
            current = ""

        if len(paragraph) <= max_length:
            current = paragraph
            continue

        # Split oversized paragraph on line boundaries first, then word boundaries
        for line in paragraph.splitlines():
            line_cand = f"{current}\n{line}".strip() if current else line
            if len(line_cand) <= max_length:
                current = line_cand
                continue
            if current:
                chunks.append(current)
                current = ""
            if len(line) <= max_length:
                current = line
                continue
            for word in line.split(" "):
                word_cand = f"{current} {word}".strip() if current else word
                if len(word_cand) <= max_length:
                    current = word_cand
                else:
                    if current:
                        chunks.append(current)
                    current = word[:max_length]

    if current:
        chunks.append(current)
    return chunks
