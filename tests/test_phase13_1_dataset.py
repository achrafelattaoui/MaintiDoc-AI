"""Tests de validation du dataset ChatML Phase 13.1 (format, provenance, sécurité, absence de fuite)."""

from __future__ import annotations

import json
from pathlib import Path


def _load_jsonl(path: str) -> list[dict]:
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def test_chatml_datasets_structure_and_non_empty() -> None:
    train = _load_jsonl("maintidoc_train.jsonl")
    val = _load_jsonl("maintidoc_validation.jsonl")
    quarantine = _load_jsonl("maintidoc_quarantine.jsonl")
    meta = _load_jsonl("maintidoc_dataset_metadata.jsonl")

    assert len(train) == 85
    assert len(val) == 23
    assert len(quarantine) == 2
    assert len(meta) == len(train) + len(val)

    for rec in train + val:
        msgs = rec["messages"]
        assert [m["role"] for m in msgs] == ["system", "user", "assistant"]
        assert all(isinstance(m["content"], str) and m["content"].strip() for m in msgs)
        assert "<retrieved_evidence>" in msgs[1]["content"]


def test_no_duplicates_and_no_split_leakage() -> None:
    train = _load_jsonl("maintidoc_train.jsonl")
    val = _load_jsonl("maintidoc_validation.jsonl")
    gold = _load_jsonl("eval/gold_v2.jsonl")

    def _q(rec: dict) -> str:
        return rec["messages"][1]["content"].split("\n\n<retrieved_evidence>")[0].strip().lower()

    train_qs = [_q(r) for r in train]
    val_qs = [_q(r) for r in val]
    test_qs = {r["question"].strip().lower() for r in gold if r["split"] == "test"}

    assert len(train_qs) == len(set(train_qs))
    assert len(val_qs) == len(set(val_qs))
    assert not (set(train_qs) & set(val_qs))
    assert not (set(train_qs) & test_qs)
    assert not (set(val_qs) & test_qs)


def test_prompt_injection_examples_present_and_safe() -> None:
    meta = _load_jsonl("maintidoc_dataset_metadata.jsonl")
    inj = [m for m in meta if m["category"] == "prompt_injection"]
    assert len(inj) == 10
    assert all(m["split"] == "train" and m["validation_status"] == "verified" for m in inj)
