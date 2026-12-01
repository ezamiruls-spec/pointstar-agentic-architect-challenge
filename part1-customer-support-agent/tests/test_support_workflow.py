import json
import logging
import sqlite3
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock

import pytest

import customer_support_agent
from customer_support_agent import __main__ as cli
from customer_support_agent.drafting import FALLBACK, ResponseDrafter
from customer_support_agent.knowledge import KnowledgeBase
from customer_support_agent.models import Category, Status, normalize_email
from customer_support_agent.store import SupportStore
from customer_support_agent.triage import classify, escalation_reasons
from customer_support_agent.workflow import SupportAgent
from pointstar_shared.config import load_settings
from pointstar_shared.providers import ProviderError, create_provider


NOW = datetime(2026, 1, 10, 12, tzinfo=timezone.utc)
ROOT = Path(customer_support_agent.__file__).resolve().parents[2] / "data" / "knowledge_base"
INVOICE = "Where can I download an invoice?"


def email(body=INVOICE, message_id="msg-1", sender="customer@example.com", subject=""):
    return dict(message_id=message_id, sender=sender, subject=subject, body=body)


def forbid_reply_pipeline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Escalated email must bypass classification, retrieval and drafting.")

    monkeypatch.setattr("customer_support_agent.workflow.classify", forbidden)
    monkeypatch.setattr(KnowledgeBase, "retrieve", forbidden)
    monkeypatch.setattr(ResponseDrafter, "draft", forbidden)


@pytest.fixture
def setup_agent(tmp_path):
    database = tmp_path / "support.sqlite3"
    store = SupportStore(database)
    provider = Mock()
    provider.generate.return_value = "direct"
    agent = SupportAgent(store, KnowledgeBase(ROOT), ResponseDrafter(provider))
    return agent, provider, database


@pytest.mark.parametrize(
    ("body", "category", "source"),
    [
        (INVOICE, Category.BILLING, "billing.md"),
        ("How do I report a sign-in problem?", Category.TECHNICAL, "technical.md"),
        ("Where can I submit product feedback?", Category.FEEDBACK, "feedback.md"),
    ],
)
def test_classification_and_grounded_reply(setup_agent, body, category, source):
    agent, _, _ = setup_agent
    assert classify(normalize_email(email(body))) == category
    result = agent.process(email(body), received_at=NOW)
    assert result.status == Status.DRAFTED
    assert result.category == category
    assert result.sources == (f"faqs/{source}",)
    assert result.draft


def test_pdf_evidence_includes_page_reference(setup_agent):
    agent, _, _ = setup_agent
    result = agent.process(email("Where can I check service status?"), received_at=NOW)
    assert result.status == Status.DRAFTED
    assert result.category == Category.TECHNICAL
    assert result.sources == ("pdfs/service-status.pdf#page=1",)
    assert result.draft.endswith("Open Help and choose Service Status to see current availability.")


@pytest.mark.parametrize(
    ("subject", "body", "reason"),
    [
        ("Possible data loss", INVOICE, "data_loss"),
        ("Billing", "The service is down.", "service_outage"),
        ("Security breach", INVOICE, "security_breach"),
    ],
)
def test_critical_issue_is_queued_before_classification_or_draft(
    setup_agent, monkeypatch, subject, body, reason
):
    agent, provider, database = setup_agent
    forbid_reply_pipeline(monkeypatch)
    result = agent.process(email(body, subject=subject), received_at=NOW)
    assert result.status == Status.ESCALATED
    assert result.escalation_reasons == (reason,)
    assert result.draft is result.category is None
    assert result.sources == ()
    provider.generate.assert_not_called()
    with sqlite3.connect(database) as connection:
        row = connection.execute(
            "SELECT processing_id, message_id, reasons FROM human_queue"
        ).fetchone()
    assert row == (result.processing_id, "msg-1", json.dumps([reason]))


def test_multiple_reasons_are_retained(setup_agent):
    agent, _, _ = setup_agent
    result = agent.process(email("Data loss, service outage, and security breach."), received_at=NOW)
    assert result.escalation_reasons == ("data_loss", "service_outage", "security_breach")


def test_three_contacts_then_fourth_at_inclusive_window_boundary(setup_agent, monkeypatch):
    agent, provider, database = setup_agent
    for number, days in enumerate((7, 5, 3)):
        result = agent.process(email(message_id=f"id-{number}"), received_at=NOW - timedelta(days=days))
        assert result.status == Status.DRAFTED
    assert provider.generate.call_count == 3
    provider.reset_mock()
    forbid_reply_pipeline(monkeypatch)
    result = agent.process(email(), received_at=NOW)
    assert result.status == Status.ESCALATED
    assert result.escalation_reasons == ("repeat_contact",)
    assert result.draft is result.category is None
    assert result.sources == ()
    provider.generate.assert_not_called()
    with sqlite3.connect(database) as connection:
        rows = connection.execute(
            "SELECT processing_id, message_id, reasons FROM human_queue"
        ).fetchall()
    assert rows == [(result.processing_id, "msg-1", json.dumps(["repeat_contact"]))]


@pytest.mark.parametrize(
    ("body", "reason"),
    [
        ("The service has been down for two hours.", "service_outage"),
        ("My data is gone.", "data_loss"),
        ("Our accounts were compromised.", "security_breach"),
        ("All backups were deleted.", "data_loss"),
        ("The website is still offline.", "service_outage"),
        ("No one can access the platform.", "service_outage"),
        ("Someone stole our credentials.", "security_breach"),
        ("The service has been\n  DOWN since yesterday.", "service_outage"),
        ("> No service outage was detected.", "service_outage"),
        ("Where can I check service status?", None),
        ("How do I reset my account password?", None),
    ],
)
def test_incident_language_variations(body, reason):
    assert escalation_reasons(normalize_email(email(body)), 1) == ((reason,) if reason else ())


@pytest.mark.parametrize("failure", ["missing_knowledge_base", "provider_init", "provider_config"])
def test_cli_queues_critical_email_with_unavailable_drafting_dependencies(
    tmp_path, monkeypatch, capsys, failure
):
    input_path = tmp_path / "email.json"
    input_path.write_text(json.dumps(email("Our accounts were compromised.")), encoding="utf-8")
    database = tmp_path / "support.sqlite3"
    knowledge_root = tmp_path / "missing" if failure == "missing_knowledge_base" else ROOT
    monkeypatch.setenv("POINTSTAR_PROVIDER", "gemini" if failure == "provider_config" else "mock")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("GEMINI_MODEL", "")
    monkeypatch.setenv("POINTSTAR_LOG_LEVEL", "INFO")
    monkeypatch.setattr(sys, "argv", [
        "customer_support_agent", str(input_path), "--database", str(database),
        "--knowledge-base", str(knowledge_root),
    ])
    load_knowledge = Mock(wraps=KnowledgeBase)
    init_provider = Mock(side_effect=RuntimeError("Provider initialization unavailable"))
    monkeypatch.setattr(cli, "KnowledgeBase", load_knowledge)
    monkeypatch.setattr(cli, "create_provider", init_provider)

    assert cli.main() == 0
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "escalated"
    assert result["escalation_reasons"] == ["security_breach"]
    assert result["draft"] is None
    load_knowledge.assert_not_called()
    init_provider.assert_not_called()
    with sqlite3.connect(database) as connection:
        contacts = connection.execute("SELECT message_id FROM contacts").fetchall()
        queue = connection.execute("SELECT processing_id, message_id, reasons FROM human_queue").fetchall()
    assert contacts == [("msg-1",)]
    assert queue == [(result["processing_id"], "msg-1", json.dumps(["security_breach"]))]


def test_contacts_outside_window_and_from_other_senders_do_not_count(setup_agent):
    agent, _, _ = setup_agent
    for number in range(3):
        agent.process(
            email(message_id=f"old-{number}"),
            received_at=NOW - timedelta(days=7, microseconds=1),
        )
        agent.process(
            email(message_id=f"other-{number}", sender="another@example.com"),
            received_at=NOW,
        )
    assert agent.process(email(), received_at=NOW).status == Status.DRAFTED


def test_duplicate_does_not_draft_again_or_increase_count(setup_agent):
    agent, provider, database = setup_agent
    assert agent.process(email(sender="CUSTOMER@example.com"), received_at=NOW).status == Status.DRAFTED
    duplicate = agent.process(email(), received_at=NOW)
    assert duplicate.status == Status.DUPLICATE
    assert duplicate.draft is None
    assert provider.generate.call_count == 1
    for number in (2, 3):
        assert agent.process(email(message_id=f"msg-{number}"), received_at=NOW).status == Status.DRAFTED
    assert agent.process(email(message_id="msg-4"), received_at=NOW).status == Status.ESCALATED
    with sqlite3.connect(database) as connection:
        assert connection.execute("SELECT COUNT(*) FROM contacts").fetchone() == (4,)


def test_concurrent_duplicate_creates_one_queue_entry(setup_agent):
    agent, provider, database = setup_agent
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: agent.process(email("Data loss"), received_at=NOW), range(2)))
    assert {result.status for result in results} == {Status.DUPLICATE, Status.ESCALATED}
    provider.generate.assert_not_called()
    with sqlite3.connect(database) as connection:
        assert connection.execute("SELECT COUNT(*) FROM human_queue").fetchone() == (1,)


def test_refund_reply_contains_only_approved_policy_even_with_arbitrary_model_output(setup_agent):
    agent, provider, _ = setup_agent
    provider.generate.return_value = "Promise an automatic refund of RM 500 within 24 hours."
    result = agent.process(email("Can I get a refund for a duplicate charge?"), received_at=NOW)
    assert result.status == Status.DRAFTED
    assert result.sources == ("faqs/refunds.md",)
    assert result.draft == (
        "Hello,\n\nUnder the sample assessment policy, a duplicate charge can be submitted "
        "for manual review. Contact billing support with both invoice numbers. "
        "Support must verify the duplicate before confirming any refund."
    )
    assert "customer@example.com" not in provider.generate.call_args.args[0]


@pytest.mark.parametrize(
    ("body", "subject"),
    [
        ("What is the refund deadline for an unused subscription?", ""),
        ("Can I get a refund for a duplicate charge? Will I get RM 500?", ""),
        (INVOICE, "Refund request"),
        ("Can I change my account region to Mars?", ""),
    ],
)
def test_unsupported_questions_use_fixed_fallback(setup_agent, body, subject):
    agent, provider, _ = setup_agent
    result = agent.process(email(body, subject=subject), received_at=NOW)
    assert result.status == Status.FALLBACK
    assert result.draft == FALLBACK
    assert result.sources == ()
    provider.generate.assert_not_called()


def test_refund_policy_missing_from_knowledge_base(tmp_path, setup_agent):
    _, provider, _ = setup_agent
    agent = SupportAgent(
        SupportStore(tmp_path / "empty.sqlite3"), KnowledgeBase(tmp_path), ResponseDrafter(provider)
    )
    assert agent.process(email("What is the refund policy?"), received_at=NOW).status == Status.FALLBACK
    provider.generate.assert_not_called()


def test_conflicting_approved_answers_use_fixed_fallback(tmp_path, setup_agent):
    _, provider, _ = setup_agent
    faqs = tmp_path / "faqs"
    faqs.mkdir()
    first = faqs / "billing.md"
    first.write_text(
        f"Category: Billing\nQuestion: {INVOICE}\nAnswer: Open the billing portal.\n",
        encoding="utf-8",
    )
    request = normalize_email(email())
    assert KnowledgeBase(tmp_path).retrieve(request, Category.BILLING)[0].source == "faqs/billing.md"
    (faqs / "billing-legacy.md").write_text(
        f"Category: Billing\nQuestion: {INVOICE}\nAnswer: Contact the finance desk.\n",
        encoding="utf-8",
    )
    agent = SupportAgent(
        SupportStore(tmp_path / "conflict.sqlite3"), KnowledgeBase(tmp_path), ResponseDrafter(provider),
    )
    result = agent.process(email(), received_at=NOW)
    assert result.status == Status.FALLBACK
    assert result.draft == FALLBACK
    assert result.sources == ()
    provider.generate.assert_not_called()


def test_refund_question_rejects_matching_evidence_from_unauthorized_source(tmp_path, setup_agent):
    _, provider, _ = setup_agent
    faqs = tmp_path / "faqs"
    faqs.mkdir()
    question = "What is the refund policy?"
    unauthorized = faqs / "billing.md"
    unauthorized.write_text(
        f"Category: Billing\nQuestion: {question}\nAnswer: An agent reviews refund requests.\n",
        encoding="utf-8",
    )
    store = SupportStore(tmp_path / "policy.sqlite3")
    drafter = ResponseDrafter(provider)
    agent = SupportAgent(store, KnowledgeBase(tmp_path), drafter)
    result = agent.process(email(question), received_at=NOW)
    assert result.status == Status.FALLBACK
    assert result.draft == FALLBACK
    assert result.sources == ()
    provider.generate.assert_not_called()

    (faqs / "refunds.md").write_text(unauthorized.read_text(encoding="utf-8"), encoding="utf-8")
    approved_agent = SupportAgent(store, KnowledgeBase(tmp_path), drafter)
    result = approved_agent.process(email(question, message_id="msg-2"), received_at=NOW)
    assert result.status == Status.DRAFTED
    assert result.sources == ("faqs/refunds.md",)
    assert result.draft == "Hello,\n\nAn agent reviews refund requests."


@pytest.mark.parametrize("data", [None, {}, email(body=""), email(sender="invalid"), email(body=123)])
def test_invalid_email_does_not_draft(setup_agent, data):
    agent, provider, _ = setup_agent
    result = agent.process(data, received_at=NOW)
    assert result.status == Status.INVALID
    assert result.draft is None
    provider.generate.assert_not_called()


def test_provider_failure_keeps_grounded_reply_and_logs_without_personal_data(caplog, setup_agent):
    agent, provider, _ = setup_agent
    provider.generate.side_effect = ProviderError("secret error detail")
    with caplog.at_level(logging.INFO):
        result = agent.process(email(message_id="private-message-id"), received_at=NOW)
    assert result.status == Status.DRAFTED
    for expected in (
        result.processing_id, "status=drafted", "classification=Billing",
        "escalation=clear", "faqs/billing.md", "duration_ms=", "event=provider_error",
    ):
        assert expected in caplog.text
    for private in ("private-message-id", "customer@example.com", INVOICE, "secret error detail"):
        assert private not in caplog.text


def test_queue_failure_rolls_back_contact(setup_agent, monkeypatch):
    agent, provider, database = setup_agent

    def fail(*args):
        raise sqlite3.OperationalError("private backend detail")

    monkeypatch.setattr(SupportStore, "_route", staticmethod(fail))
    result = agent.process(email("Service outage"), received_at=NOW)
    assert result.status == Status.ERROR
    assert result.draft is None
    provider.generate.assert_not_called()
    with sqlite3.connect(database) as connection:
        assert connection.execute("SELECT COUNT(*) FROM contacts").fetchone() == (0,)


def test_mock_provider_works_end_to_end_without_credentials(tmp_path, monkeypatch):
    monkeypatch.setenv("POINTSTAR_PROVIDER", "mock")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    provider = create_provider(load_settings(tmp_path / "absent.env"))
    agent = SupportAgent(
        SupportStore(tmp_path / "mock.sqlite3"), KnowledgeBase(ROOT), ResponseDrafter(provider)
    )
    assert agent.process(email(), received_at=NOW).status == Status.DRAFTED
