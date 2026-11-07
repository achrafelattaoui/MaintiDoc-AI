"""Unit tests for the corpus validation script (scripts/check_corpus.py)."""

from pathlib import Path

import pytest

from scripts.check_corpus import validate_corpus


@pytest.fixture
def sample_corpus_dir(tmp_path: Path) -> tuple[Path, Path]:
    """Create a temporary valid corpus directory with raw folders and sample PDFs."""
    data_dir = tmp_path / "data"
    raw_dir = data_dir / "raw"
    pompes_dir = raw_dir / "pompes"
    compresseurs_dir = raw_dir / "compresseurs"

    pompes_dir.mkdir(parents=True)
    compresseurs_dir.mkdir(parents=True)

    # Create dummy PDF files
    (pompes_dir / "PUMP-001.pdf").write_bytes(b"%PDF-1.4 sample content")
    (compresseurs_dir / "COMP-002.pdf").write_bytes(b"%PDF-1.4 sample content")

    csv_path = data_dir / "metadata.csv"
    csv_lines = [
        "document_id,titre,famille,modele,version,type_doc,langue,licence,groupes_acces",
        'PUMP-001,Manuel Pompes,pompes,M-10,1.0,manuel,fr,CC-BY-4.0,"techniciens_pompes"',
        "COMP-002,Guide,compresseurs,C-20,2.0,guide,fr,CC-BY-4.0,techniciens_compresseurs",
    ]
    csv_path.write_text("\n".join(csv_lines) + "\n", encoding="utf-8")

    return csv_path, raw_dir


def test_validate_corpus_valid(sample_corpus_dir: tuple[Path, Path]) -> None:
    """Test validation succeeds on a clean and properly structured corpus."""
    csv_path, raw_dir = sample_corpus_dir
    errors = validate_corpus(csv_path=csv_path, raw_dir=raw_dir)
    assert errors == []


def test_validate_corpus_duplicate_id(sample_corpus_dir: tuple[Path, Path]) -> None:
    """Test validation fails when duplicate document_id is present in metadata."""
    csv_path, raw_dir = sample_corpus_dir
    duplicate_content = (
        "document_id,titre,famille,modele,version,type_doc,langue,licence,groupes_acces\n"
        "PUMP-001,Manuel Pompes A,pompes,M-10,1.0,manuel,fr,CC-BY-4.0,techniciens_pompes\n"
        "PUMP-001,Manuel Pompes B,pompes,M-10,1.1,manuel,fr,CC-BY-4.0,techniciens_pompes\n"
    )
    csv_path.write_text(duplicate_content, encoding="utf-8")

    errors = validate_corpus(csv_path=csv_path, raw_dir=raw_dir)
    assert any("Duplicate document_id found" in err for err in errors)


def test_validate_corpus_missing_pdf(sample_corpus_dir: tuple[Path, Path]) -> None:
    """Test validation fails when a referenced PDF file does not exist on disk."""
    csv_path, raw_dir = sample_corpus_dir
    missing_file_content = (
        "document_id,titre,famille,modele,version,type_doc,langue,licence,groupes_acces\n"
        "PUMP-NONEXISTENT,Manuel Inconnu,pompes,M-99,1.0,manuel,fr,CC-BY-4.0,techniciens_pompes\n"
    )
    csv_path.write_text(missing_file_content, encoding="utf-8")

    errors = validate_corpus(csv_path=csv_path, raw_dir=raw_dir)
    assert any("PDF not found" in err for err in errors)


def test_validate_corpus_invalid_access_group(sample_corpus_dir: tuple[Path, Path]) -> None:
    """Test validation fails when an unauthorized access group is specified."""
    csv_path, raw_dir = sample_corpus_dir
    invalid_group_content = (
        "document_id,titre,famille,modele,version,type_doc,langue,licence,groupes_acces\n"
        "PUMP-001,Manuel Pompes,pompes,M-10,1.0,manuel,fr,CC-BY-4.0,groupe_inconnu_admin\n"
    )
    csv_path.write_text(invalid_group_content, encoding="utf-8")

    errors = validate_corpus(csv_path=csv_path, raw_dir=raw_dir)
    assert any("unauthorized access group" in err for err in errors)


def test_validate_corpus_empty_version_or_license(sample_corpus_dir: tuple[Path, Path]) -> None:
    """Test validation fails when version or licence field is empty."""
    csv_path, raw_dir = sample_corpus_dir
    empty_fields_content = (
        "document_id,titre,famille,modele,version,type_doc,langue,licence,groupes_acces\n"
        "PUMP-001,Manuel Pompes,pompes,M-10,,manuel,fr,,techniciens_pompes\n"
    )
    csv_path.write_text(empty_fields_content, encoding="utf-8")

    errors = validate_corpus(csv_path=csv_path, raw_dir=raw_dir)
    assert any("'version' cannot be empty" in err for err in errors)
    assert any("'licence' cannot be empty" in err for err in errors)
