from pathlib import Path

import customer_support_agent


def test_package_and_knowledge_base_layout():
    part_root = Path(customer_support_agent.__file__).resolve().parents[2]
    knowledge_base = part_root / "data" / "knowledge_base"
    assert "invoice" in (knowledge_base / "faqs" / "account.md").read_text(encoding="utf-8")
    assert (knowledge_base / "pdfs").is_dir()
