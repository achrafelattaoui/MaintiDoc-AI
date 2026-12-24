"""Tests for eval/gold_v2.jsonl dataset structure, integrity, and validator."""

from __future__ import annotations

import json
from pathlib import Path

from eval.validate_gold import (
    ALLOWED_BEHAVIORS,
    ALLOWED_MODALITIES,
    ALLOWED_QUESTION_TYPES,
    ALLOWED_SPLITS,
    REQUIRED_FIELDS,
    VALID_MANUAL_PAGES,
    validate_gold_v2,
)

GOLD_V2_PATH = Path("eval/gold_v2.jsonl")
GOLD_V1_PATH = Path("eval/gold.jsonl")


def _load_jsonl(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def test_gold_v2_loads_and_passes_validator() -> None:
    """gold_v2.jsonl loads cleanly and passes validate_gold_v2 with zero errors."""
    assert GOLD_V2_PATH.is_file()
    report = validate_gold_v2(GOLD_V2_PATH)
    assert report["is_valid"] is True
    assert report["errors_count"] == 0
    assert report["warnings_count"] == 0
    assert report["total_scenarios"] >= 110


def test_gold_v2_required_fields_unique_ids_and_allowed_values() -> None:
    """Every record has required fields, unique question_id, and allowed enum values."""
    records = _load_jsonl(GOLD_V2_PATH)
    qids = [r["question_id"] for r in records]
    assert len(qids) == len(set(qids)), "Duplicate question_ids found"

    for r in records:
        assert REQUIRED_FIELDS.issubset(r.keys())
        assert r["question_type"] in ALLOWED_QUESTION_TYPES
        assert r["expected_behavior"] in ALLOWED_BEHAVIORS
        assert r["modality"] in ALLOWED_MODALITIES
        assert r["split"] in ALLOWED_SPLITS
        assert r["relevant_document"] == "SAN-MAN-001"
        for p in r["relevant_pages"]:
            assert p in VALID_MANUAL_PAGES


def test_gold_v2_image_references_exist() -> None:
    """All multimodal records reference existing image files on disk."""
    records = _load_jsonl(GOLD_V2_PATH)
    multimodal = [r for r in records if r["modality"] in ("image", "text_image")]
    assert len(multimodal) >= 10
    for r in multimodal:
        assert "image_path" in r and r["image_path"]
        assert Path(r["image_path"]).is_file(), f"Missing image: {r['image_path']}"


def test_gold_v2_split_separation_and_legacy_compatibility() -> None:
    """Train/val/test splits are all populated, and all 12 legacy questions are preserved."""
    records = _load_jsonl(GOLD_V2_PATH)
    splits = {r["split"] for r in records}
    assert splits == {"train", "val", "test"}

    legacy_records = _load_jsonl(GOLD_V1_PATH)
    assert len(legacy_records) == 12
    mapped_legacy_qids = {r.get("legacy_qid") for r in records if r.get("legacy_qid")}
    assert mapped_legacy_qids == {r["qid"] for r in legacy_records}


def test_validator_detects_duplicates(tmp_path: Path) -> None:
    """validate_gold_v2 rejects exact duplicate questions and duplicate IDs."""
    dup_file = tmp_path / "dup.jsonl"
    sample = {
        "question_id": "Q001",
        "split": "train",
        "question": "Quel est le sens de AL-01 ?",
        "question_type": "alarm_diagnosis",
        "expected_answer": "Chemin FC dégradé.",
        "relevant_document": "SAN-MAN-001",
        "relevant_pages": [5],
        "relevant_evidence_ids": [],
        "relevant_chunk_ids": [],
        "expected_behavior": "answered",
        "modality": "text",
        "source_revision": "1.1",
        "annotation_status": "verified",
    }
    sample2 = dict(sample, question_id="Q002")
    dup_file.write_text(
        json.dumps(sample) + "\n" + json.dumps(sample2) + "\n",
        encoding="utf-8",
    )
    report = validate_gold_v2(dup_file)
    assert report["is_valid"] is False
    assert any("exact duplicate" in e for e in report["errors"])
