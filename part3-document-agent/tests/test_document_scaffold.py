from pathlib import Path

import document_agent


def test_package_and_sample_document():
    part_root = Path(document_agent.__file__).resolve().parents[2]
    sample = part_root / "data" / "sample_document.md"
    assert "Cedar Workspace" in sample.read_text(encoding="utf-8")
