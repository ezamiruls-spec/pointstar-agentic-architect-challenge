# Part 1 · Customer support agent

The agent accepts one JSON email at a time and returns a JSON result with a processing ID, status, optional category and draft, escalation reasons, and source IDs. SQLite persists contact history and the human review queue.

## Run locally

From the repository root in PowerShell, using the virtual environment from the [root setup guide](../README.md):

```powershell
.\.venv\Scripts\python.exe -m pip install -r part1-customer-support-agent/requirements.txt
$env:PYTHONPATH = 'part1-customer-support-agent/src'
$env:POINTSTAR_PROVIDER = 'mock'
.\.venv\Scripts\python.exe -m customer_support_agent part1-customer-support-agent/data/sample_email.json --database part1-customer-support-agent/support.sqlite3
.\.venv\Scripts\python.exe -m pytest
```

Use a fresh database file to replay the sample. The same message ID in the same database returns `duplicate`. Send a stable `message_id`, a bare `sender` email address, and at least one of `subject` or `body`. The normal input is a plain-text email already parsed by a trusted inbound adapter. Output is written to stdout and logs are written to stderr.

## Workflow and escalation

1. Validate and normalize the email. Use a server-assigned UTC arrival time. The Python entry point accepts a trusted timezone-aware time for tests or ingestion.
2. Within a single SQLite write transaction, suppress duplicate IDs, record the contact, count that sender's contacts in the inclusive rolling seven-day window, and evaluate deterministic critical-mention rules. Data loss, service outage, security breach, and a fourth distinct contact each qualify independently. Critical mentions can appear in the subject or body.
3. When a rule fires, insert a human queue record in the same transaction. The case contains its processing ID, original message ID, reasons, and queue time. Escalated results have a null draft. The CLI defers loading the knowledge base until after triage and initializes the provider only when approved evidence supports a draft. If queue insertion fails, the contact insert rolls back.
4. Otherwise classify the email as Billing, Technical, or Feedback, then look for a complete approved question and answer. An unsupported or ambiguous request gets a fixed fallback directing the customer to human support.
5. For an approved answer, copy its text into the draft verbatim. The shared Gemini or mock provider can select a greeting from two fixed choices and receives only the category. Application code owns all factual claims and uses the default greeting when the provider returns an invalid label or a provider error.

The local human queue is the SQLite `human_queue` table. To review it, query `SELECT processing_id, message_id, reasons, queued_at FROM human_queue ORDER BY queued_at;` with a SQLite client. An upstream mail system can look up the original message by ID. The database retains sender addresses for counting and should be kept private. Logs contain generated processing IDs, decisions, source IDs, duration, and sanitized error types.

## Approved knowledge base

Files under `data/knowledge_base/faqs/` use one or more records with a `Category:` line, one or more consecutive `Question:` lines, and an `Answer:` line. Text-readable PDFs in `pdfs/` use the same format and cite the matching page. Only curated files should be placed in those directories. Refund requests require an exact normalized approved question and evidence from `faqs/refunds.md` or `pdfs/refunds.pdf`. The bundled policy is fictional assessment data.

Retrieval uses the body when present and otherwise the subject. It normalizes case, punctuation, and whitespace and requires the full question to match. That deliberately favors precision over coverage. Add reviewed question aliases for common phrasing.

## Known limitations

- The CLI accepts normalized JSON and produces drafts and local queue records. Inbox integration, delivery, queue notifications, and agent assignment are integration points.
- The escalation rules recognize a finite set of phrases. Quoted or negated mentions can trigger review, and novel wording can be missed.
- Greetings, signatures, multi-question emails, and unlisted paraphrases may require manual help. Scanned PDFs require text extraction before ingestion.
- SQLite suits this single-host demo. A production deployment needs authenticated customer identity, a shared queue, and data retention controls. Live Gemini is optional and the tests run offline.
