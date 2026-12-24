"""Tests de validation du dataset enrichi Phase 13.3 (maintidoc_train_v2.jsonl)."""

from __future__ import annotations

import json
from pathlib import Path


def _load(path: str) -> list[dict]:
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def test_v2_dataset_enrichment_integrity_and_no_leakage() -> None:
    v1 = _load("maintidoc_train.jsonl")
    v2 = _load("maintidoc_train_v2.jsonl")
    val = _load("maintidoc_validation.jsonl")
    gold = _load("eval/gold_v2.jsonl")
    meta_v2 = _load("maintidoc_dataset_metadata_v2.jsonl")

    assert len(v1) == 85  # v1 pilot preserved intact
    assert len(v2) == 105
    assert len(meta_v2) == len(v2) + len(val)

    def _q(rec: dict) -> str:
        return rec["messages"][1]["content"].split("\n\n<retrieved_evidence>")[0].strip().lower()

    v2_qs = [_q(r) for r in v2]
    val_qs = {_q(r) for r in val}
    test_qs = {r["question"].strip().lower() for r in gold if r["split"] == "test"}

    assert len(v2_qs) == len(set(v2_qs))
    assert not (set(v2_qs) & val_qs)
    assert not (set(v2_qs) & test_qs)
