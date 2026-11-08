#!/usr/bin/env python3
"""Corpus metadata and document validation script for MaintiDoc."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

REQUIRED_COLUMNS: set[str] = {
    "document_id",
    "titre",
    "famille",
    "modele",
    "version",
    "type_doc",
    "langue",
    "licence",
    "groupes_acces",
}

VALID_ACCESS_GROUPS: set[str] = {
    "techniciens_stockage",
    "techniciens_reseau",
    "responsables",
}

VALID_FAMILIES: set[str] = {
    "stockage",
    "reseau",
    "pompes",
    "compresseurs",
}


def validate_corpus(
    csv_path: Path | str,
    raw_dir: Path | str | None = None,
) -> list[str]:
    """Validate metadata CSV and check existence of raw PDF files.

    Args:
        csv_path: Path to the metadata CSV file.
        raw_dir: Base directory where raw family folders reside.

    Returns:
        A list of error messages. Empty list if validation succeeds.
    """
    csv_file = Path(csv_path)
    errors: list[str] = []

    if not csv_file.exists():
        return [f"Metadata file not found: {csv_file}"]

    try:
        df = pd.read_csv(csv_file, dtype=str)
    except Exception as exc:
        return [f"Failed to read CSV file {csv_file}: {exc}"]

    # 1. Check required columns
    missing_cols = REQUIRED_COLUMNS - set(df.columns)
    if missing_cols:
        errors.append(f"Missing required columns in CSV: {sorted(missing_cols)}")
        return errors

    if df.empty:
        errors.append("Metadata file is empty.")
        return errors

    # Determine base directory for data/raw
    if raw_dir is not None:
        base_raw = Path(raw_dir)
    else:
        if (csv_file.parent / "raw").exists():
            base_raw = csv_file.parent / "raw"
        elif (csv_file.parent.parent / "data" / "raw").exists():
            base_raw = csv_file.parent.parent / "data" / "raw"
        else:
            base_raw = csv_file.parent / "raw"

    # 2. Check document_id uniqueness
    doc_ids = df["document_id"].astype(str).str.strip()
    duplicates = doc_ids[doc_ids.duplicated(keep=False)].unique()
    if len(duplicates) > 0:
        errors.append(f"Duplicate document_id found: {list(duplicates)}")

    # 3. Row-by-row validation
    for idx, row in df.iterrows():
        row_num = idx + 2
        doc_id = str(row.get("document_id", "")).strip()
        famille = str(row.get("famille", "")).strip().lower()
        version = str(row.get("version", "")).strip()
        licence = str(row.get("licence", "")).strip()
        groupes_raw = str(row.get("groupes_acces", "")).strip()

        if not doc_id or doc_id == "nan":
            errors.append(f"Row {row_num}: document_id cannot be empty.")
            continue

        if not version or version == "nan":
            errors.append(f"Row {row_num} [{doc_id}]: 'version' cannot be empty.")

        if not licence or licence == "nan":
            errors.append(f"Row {row_num} [{doc_id}]: 'licence' cannot be empty.")

        if famille not in VALID_FAMILIES:
            errors.append(
                f"Row {row_num} [{doc_id}]: invalid famille '{famille}'. "
                f"Must be one of {sorted(VALID_FAMILIES)}."
            )

        if not groupes_raw or groupes_raw == "nan":
            errors.append(
                f"Row {row_num} [{doc_id}]: 'groupes_acces' must contain at least one group."
            )
        else:
            groups = [
                g.strip()
                for g in groupes_raw.replace(";", ",").split(",")
                if g.strip()
            ]
            if not groups:
                errors.append(
                    f"Row {row_num} [{doc_id}]: 'groupes_acces' contains no valid group names."
                )
            for grp in groups:
                if grp not in VALID_ACCESS_GROUPS:
                    errors.append(
                        f"Row {row_num} [{doc_id}]: unauthorized access group '{grp}'. "
                        f"Allowed groups are: {sorted(VALID_ACCESS_GROUPS)}."
                    )

        pdf_name = doc_id if doc_id.lower().endswith(".pdf") else f"{doc_id}.pdf"
        expected_pdf_path = base_raw / famille / pdf_name

        if not expected_pdf_path.is_file():
            errors.append(
                f"Row {row_num} [{doc_id}]: PDF not found at '{expected_pdf_path}'."
            )

    return errors


def main() -> None:
    """CLI entry point for corpus validation."""
    parser = argparse.ArgumentParser(
        description="Verify metadata.csv and check raw PDF document files for MaintiDoc."
    )
    parser.add_argument(
        "--file",
        "-f",
        type=Path,
        default=Path("data/metadata.csv"),
        help="Path to metadata CSV (default: data/metadata.csv)",
    )
    parser.add_argument(
        "--raw-dir",
        "-r",
        type=Path,
        default=None,
        help="Path to raw documents directory (default: data/raw)",
    )

    args = parser.parse_args()

    target_csv = args.file
    if not target_csv.exists() and Path("data/metadata.example.csv").exists():
        print(f"Notice: '{target_csv}' not found. Falling back to 'data/metadata.example.csv'.")
        target_csv = Path("data/metadata.example.csv")

    print(f"=== MaintiDoc Corpus Validation: {target_csv} ===")
    errors = validate_corpus(csv_path=target_csv, raw_dir=args.raw_dir)

    if errors:
        print(f"\n[FAILURE] Validation failed with {len(errors)} error(s):")
        for err in errors:
            print(f"  - {err}")
        sys.exit(1)

    print("\n[SUCCESS] Corpus validation passed! All documents and metadata are valid.")
    sys.exit(0)


if __name__ == "__main__":
    main()
