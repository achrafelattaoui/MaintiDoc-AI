"""Automated validator for eval/gold_v2.jsonl dataset."""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

REQUIRED_FIELDS = {
    "question_id",
    "split",
    "question",
    "question_type",
    "expected_answer",
    "relevant_document",
    "relevant_pages",
    "relevant_evidence_ids",
    "relevant_chunk_ids",
    "expected_behavior",
    "modality",
    "source_revision",
    "annotation_status",
}

ALLOWED_QUESTION_TYPES = {
    "factual",
    "alarm_diagnosis",
    "technical_code",
    "maintenance_procedure",
    "component",
    "table_lookup",
    "multi_hop",
    "visual_diagram",
    "ambiguous",
    "unanswerable",
}

ALLOWED_BEHAVIORS = {"answered", "abstained", "needs_clarification"}
ALLOWED_MODALITIES = {"text", "image", "text_image"}
ALLOWED_SPLITS = {"train", "val", "test"}
ALLOWED_ANNOTATION_STATUSES = {"verified", "needs_human_review"}

VALID_MANUAL_PAGES = {1, 2, 3, 4, 5, 6, 7, 9}  # Page 8 is blank in SAN-MAN-001


def _tokenize(text: str) -> set[str]:
    return {w for w in re.findall(r"\w+", text.lower()) if len(w) > 2}


def jaccard_similarity(a: str, b: str) -> float:
    ta, tb = _tokenize(a), _tokenize(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def validate_gold_v2(
    gold_path: Path = Path("eval/gold_v2.jsonl"),
    similarity_threshold: float = 0.80,
) -> dict[str, Any]:
    """Validate gold_v2.jsonl structure, semantics, references, images, and duplicates."""
    if not gold_path.is_file():
        raise FileNotFoundError(f"Dataset not found: {gold_path}")

    errors: list[str] = []
    warnings: list[str] = []
    records: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    seen_questions_norm: dict[str, str] = {}

    with gold_path.open("r", encoding="utf-8") as f:
        for line_no, raw_line in enumerate(f, 1):
            line = raw_line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError as exc:
                errors.append(f"Line {line_no}: invalid JSON ({exc})")
                continue

            missing = REQUIRED_FIELDS - set(rec.keys())
            if missing:
                errors.append(f"Line {line_no}: missing fields {sorted(missing)}")
                continue

            qid = str(rec["question_id"])
            if qid in seen_ids:
                errors.append(f"{qid}: duplicate question_id")
            seen_ids.add(qid)

            if rec["question_type"] not in ALLOWED_QUESTION_TYPES:
                errors.append(f"{qid}: invalid question_type '{rec['question_type']}'")
            if rec["expected_behavior"] not in ALLOWED_BEHAVIORS:
                errors.append(f"{qid}: invalid expected_behavior '{rec['expected_behavior']}'")
            if rec["modality"] not in ALLOWED_MODALITIES:
                errors.append(f"{qid}: invalid modality '{rec['modality']}'")
            if rec["split"] not in ALLOWED_SPLITS:
                errors.append(f"{qid}: invalid split '{rec['split']}'")
            if rec["annotation_status"] not in ALLOWED_ANNOTATION_STATUSES:
                errors.append(f"{qid}: invalid annotation_status '{rec['annotation_status']}'")

            if rec["relevant_document"] != "SAN-MAN-001":
                errors.append(f"{qid}: unexpected relevant_document '{rec['relevant_document']}'")

            pages = rec.get("relevant_pages", [])
            if not isinstance(pages, list) or not all(isinstance(p, int) for p in pages):
                errors.append(f"{qid}: relevant_pages must be a list of ints")
            else:
                invalid_pages = [p for p in pages if p not in VALID_MANUAL_PAGES]
                if invalid_pages:
                    errors.append(f"{qid}: invalid/blank pages referenced {invalid_pages}")

            # Behavior coherence checks
            behavior = rec["expected_behavior"]
            if behavior == "answered" and not pages:
                errors.append(f"{qid}: behavior='answered' requires at least one relevant_page")
            if not str(rec.get("expected_answer", "")).strip():
                errors.append(f"{qid}: expected_answer cannot be empty")

            # Image existence check
            modality = rec["modality"]
            img_path = rec.get("image_path")
            if modality in ("image", "text_image"):
                if not img_path:
                    errors.append(f"{qid}: modality='{modality}' requires 'image_path'")
                elif not Path(img_path).is_file():
                    errors.append(f"{qid}: image_path does not exist: '{img_path}'")
            elif img_path and not Path(img_path).is_file():
                errors.append(f"{qid}: image_path does not exist: '{img_path}'")

            # Exact duplicate check
            q_norm = re.sub(r"\s+", " ", rec["question"].strip().lower())
            if q_norm in seen_questions_norm:
                errors.append(f"{qid}: exact duplicate question of {seen_questions_norm[q_norm]}")
            seen_questions_norm[q_norm] = qid

            records.append(rec)

    # Near-duplicate detection across records (especially across splits)
    near_duplicates: list[dict[str, Any]] = []
    for i in range(len(records)):
        for j in range(i + 1, len(records)):
            sim = jaccard_similarity(records[i]["question"], records[j]["question"])
            if sim >= similarity_threshold:
                near_duplicates.append({
                    "qid_a": records[i]["question_id"],
                    "split_a": records[i]["split"],
                    "qid_b": records[j]["question_id"],
                    "split_b": records[j]["split"],
                    "similarity": round(sim, 3),
                })
                if records[i]["split"] != records[j]["split"]:
                    warnings.append(
                        f"Near-duplicate across splits: {records[i]['question_id']} ({records[i]['split']}) "
                        f"~ {records[j]['question_id']} ({records[j]['split']}) sim={sim:.2f}"
                    )

    needs_review = [r["question_id"] for r in records if r.get("annotation_status") == "needs_human_review"]

    by_type = dict(Counter(r["question_type"] for r in records))
    by_split = dict(Counter(r["split"] for r in records))
    by_behavior = dict(Counter(r["expected_behavior"] for r in records))
    by_modality = dict(Counter(r["modality"] for r in records))

    report = {
        "dataset_path": str(gold_path),
        "total_scenarios": len(records),
        "is_valid": len(errors) == 0,
        "errors_count": len(errors),
        "errors": errors,
        "warnings_count": len(warnings),
        "warnings": warnings,
        "near_duplicates": near_duplicates,
        "needs_human_review_count": len(needs_review),
        "needs_human_review_ids": needs_review,
        "distributions": {
            "question_type": by_type,
            "split": by_split,
            "expected_behavior": by_behavior,
            "modality": by_modality,
        },
    }
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate MaintiDoc gold_v2.jsonl")
    parser.add_argument("--gold", type=Path, default=Path("eval/gold_v2.jsonl"))
    parser.add_argument("--out", type=Path, default=Path("eval/gold_v2_validation_report.json"))
    args = parser.parse_args()

    report = validate_gold_v2(args.gold)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Validated {report['total_scenarios']} scenarios | Valid: {report['is_valid']} | Errors: {report['errors_count']} | Warnings: {report['warnings_count']}")
    if report["errors"]:
        for err in report["errors"]:
            print("ERROR:", err)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
