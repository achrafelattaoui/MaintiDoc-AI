#!/usr/bin/env python3
"""CLI script for idempotent ingestion of technical manuals into PGVector."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

from app.rag.embeddings import (
    MockTextEmbedder,
    MockVisualEmbedder,
    get_text_embedder,
    get_visual_embedder,
)
from app.rag.ingest import DocumentExtractor
from app.rag.store import PgVectorStore


def load_legacy_precomputed_embeddings(
    legacy_dir: Path,
) -> tuple[dict[str, list[float]], dict[str, list[float]]]:
    """Load precomputed embeddings from legacy prototype artifacts if available."""
    text_embeddings: dict[str, list[float]] = {}
    image_embeddings: dict[str, list[float]] = {}

    vs_path = legacy_dir / "indices" / "llamaindex_text" / "default__vector_store.json"
    docstore_path = legacy_dir / "indices" / "llamaindex_text" / "docstore.json"
    if vs_path.is_file() and docstore_path.is_file():
        try:
            with open(vs_path, encoding="utf-8") as f:
                vs_data = json.load(f)
            with open(docstore_path, encoding="utf-8") as f:
                docstore_data = json.load(f)

            emb_dict = vs_data.get("embedding_dict", {})
            docs = docstore_data.get("docstore/data", {})
            for node_id, vector in emb_dict.items():
                node_meta = docs.get(node_id, {}).get("__data__", {}).get("metadata", {})
                element_id = node_meta.get("element_id") or node_meta.get("evidence_id")
                if element_id:
                    text_embeddings[element_id] = [float(x) for x in vector]
        except Exception:
            pass

    npz_path = legacy_dir / "indices" / "clip_schemas.npz"
    meta_path = legacy_dir / "indices" / "clip_metadata.json"
    if npz_path.is_file() and meta_path.is_file():
        try:
            npz = np.load(npz_path)
            vectors = npz["embeddings"]
            with open(meta_path, encoding="utf-8") as f:
                records = json.load(f)
            for idx, rec in enumerate(records):
                eid = rec.get("element_id")
                if eid and idx < len(vectors):
                    image_embeddings[eid] = [float(x) for x in vectors[idx]]
        except Exception:
            pass

    return text_embeddings, image_embeddings


def ingest_document(
    pdf_path: Path,
    document_id: str,
    title: str,
    version: str,
    family: str,
    access_groups: list[str],
    license_name: str = "CC-BY-4.0",
    use_mock: bool = False,
    legacy_dir: Path | None = None,
    force: bool = False,
) -> str:
    """Extract and idempotently ingest a PDF manual into PostgreSQL + pgvector."""
    start_time = time.perf_counter()
    store = PgVectorStore()
    applied_mig = store.apply_migrations()
    if applied_mig:
        print(f"Applied database migrations: {applied_mig}")

    text_embedder = get_text_embedder(mock=use_mock)
    visual_embedder = get_visual_embedder(mock=use_mock)

    # Startup model verification and display
    print(
        f"[EMBEDDER] Text  : {text_embedder.model_name} (rev: {text_embedder.model_version})\n"
        f"[EMBEDDER] Visual: {visual_embedder.model_name} (rev: {visual_embedder.model_version})"
    )

    if not use_mock:
        if isinstance(text_embedder, MockTextEmbedder):
            raise RuntimeError("MockTextEmbedder detected without explicit --mock flag.")
        if isinstance(visual_embedder, MockVisualEmbedder):
            raise RuntimeError("MockVisualEmbedder detected without explicit --mock flag.")

    extractor = DocumentExtractor()
    doc_record, text_chunks, image_items = extractor.extract_document(
        pdf_path=pdf_path,
        document_id=document_id,
        title=title,
        version=version,
        equipment_family=family,
        access_groups=access_groups,
        license_name=license_name,
    )

    doc_record["embedding_text_model"] = text_embedder.model_name
    doc_record["embedding_text_version"] = text_embedder.model_version
    doc_record["embedding_visual_model"] = visual_embedder.model_name
    doc_record["embedding_visual_version"] = visual_embedder.model_version

    # Check status before computing embeddings to ensure fast idempotency
    existing_status = (
        "UPDATE_REQUIRED"
        if force
        else store.check_document_status(
            document_id=document_id,
            content_hash=doc_record["content_hash"],
            text_model=text_embedder.model_name,
            text_version=text_embedder.model_version,
            visual_model=visual_embedder.model_name,
            visual_version=visual_embedder.model_version,
            ingest_config_hash=doc_record.get("ingest_config_hash"),
        )
    )

    if existing_status == "UNCHANGED":
        h = doc_record["content_hash"][:12]
        print(
            f"[IDEMPOTENT] Document '{document_id}' (hash: {h}, "
            f"models: {text_embedder.model_name}/{visual_embedder.model_name}) is up-to-date."
        )
        return "UNCHANGED"

    print(
        f"Processing document '{document_id}': "
        f"{len(text_chunks)} text/table chunks, {len(image_items)} figures "
        f"(status: {existing_status})."
    )

    # Check precomputed embeddings if legacy_dir is provided and not using real models
    pre_text: dict[str, list[float]] = {}
    pre_img: dict[str, list[float]] = {}
    if use_mock and legacy_dir and legacy_dir.is_dir():
        pre_text, pre_img = load_legacy_precomputed_embeddings(legacy_dir)

    # Filter out evaluation material: ni chunk, ni embedding, ni canal lexical
    indexable_chunks = [
        c for c in text_chunks if c.get("element_type") != "evaluation_material"
    ]
    eval_count = len(text_chunks) - len(indexable_chunks)
    if eval_count:
        print(f"Excluded {eval_count} evaluation material elements from indexation.")

    # Attach embeddings to text chunks
    print("Computing dense text embeddings with real model...")
    t_start = time.perf_counter()
    for chunk in indexable_chunks:
        eid = chunk["element_id"]
        pref = chunk["metadata"].get("element_prefix")
        if eid in pre_text:
            chunk["embedding"] = pre_text[eid]
        elif pref and pref in pre_text:
            chunk["embedding"] = pre_text[pref]
        else:
            chunk["embedding"] = text_embedder.embed_text(chunk["content"])
    t_text_duration = time.perf_counter() - t_start

    # Attach embeddings to image items (skip decorative cover/header images)
    print("Computing visual embeddings with real model...")
    v_start = time.perf_counter()
    for item in image_items:
        if item.get("element_type") == "decorative":
            item["embedding"] = None
            continue
        eid = item["element_id"]
        if eid in pre_img:
            item["embedding"] = pre_img[eid]
        elif "image_bytes" in item:
            item["embedding"] = visual_embedder.embed_image(item["image_bytes"])
        else:
            item["embedding"] = visual_embedder.embed_image(Path(item["image_path"]))
    t_visual_duration = time.perf_counter() - v_start

    # Upsert into PostgreSQL
    result_status = store.upsert_document(
        document=doc_record,
        text_chunks=indexable_chunks,
        image_items=image_items,
        force=force,
    )

    total_duration = time.perf_counter() - start_time
    print(
        f"[SUCCESS] Document '{document_id}' successfully saved with status: {result_status}.\n"
        f"Durations (CPU): text={t_text_duration:.2f}s, visual={t_visual_duration:.2f}s, "
        f"total={total_duration:.2f}s."
    )
    return result_status


def main() -> None:
    """CLI entry point for corpus ingestion."""
    parser = argparse.ArgumentParser(description="Ingest manuals into PostgreSQL pgvector.")
    parser.add_argument(
        "--file",
        type=Path,
        default=Path("legacy/Manuel_Maintenance_SAN_Projet_Integrateur.pdf"),
        help="Path to PDF file",
    )
    parser.add_argument("--doc-id", default="SAN-MAN-001", help="Document ID")
    parser.add_argument("--title", default="Manuel SAN-LAB 2000", help="Document Title")
    parser.add_argument("--version", default="1.1", help="Document Version")
    parser.add_argument("--family", default="SAN", help="Equipment Family")
    parser.add_argument(
        "--groups",
        default="techniciens_stockage,responsables",
        help="Comma-separated access groups",
    )
    parser.add_argument("--license", default="CC-BY-SA-4.0", help="Document License")
    parser.add_argument("--mock", action="store_true", help="Force fast mock embeddings")
    parser.add_argument(
        "--force", action="store_true", help="Force complete re-ingestion even if unchanged"
    )
    parser.add_argument(
        "--legacy-dir", type=Path, default=Path("legacy"), help="Path to legacy dir"
    )

    args = parser.parse_args()

    if not args.file.is_file():
        # Check alternative locations
        alt_paths = [
            Path("Manuel_Maintenance_SAN_Projet_Integrateur.pdf"),
            Path("../MaintiDoc_SAN/MaintiDoc_SAN/Manuel_Maintenance_SAN_Projet_Integrateur.pdf"),
        ]
        found = False
        for alt in alt_paths:
            if alt.is_file():
                args.file = alt
                found = True
                break
        if not found:
            print(f"[ERROR] PDF file not found: {args.file}")
            sys.exit(1)

    access_groups = [g.strip() for g in args.groups.split(",") if g.strip()]

    try:
        status = ingest_document(
            pdf_path=args.file,
            document_id=args.doc_id,
            title=args.title,
            version=args.version,
            family=args.family,
            access_groups=access_groups,
            license_name=args.license,
            use_mock=args.mock,
            legacy_dir=args.legacy_dir if args.legacy_dir.is_dir() else None,
            force=args.force,
        )
        sys.exit(0 if status in ("CREATED", "UPDATED", "UNCHANGED") else 1)
    except Exception as exc:
        print(f"[FATAL] Ingestion failed: {type(exc).__name__}: {exc}")
        sys.exit(1)


if __name__ == "__main__":
    main()
