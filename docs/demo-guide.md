# Interview demonstration guide

**Candidate:** Ezamirul Syakir bin Shekh Abdul Halim

## Opening

“I built three small Python workflows for the PointStar assessment. The support agent checks escalation before drafting, the scraper bounds noisy and long content, and the document agent uses memory and arithmetic selectively. I can demonstrate all three locally with deterministic inputs.”

Keep the [one-page architecture summary](../Architecture-Summary.pdf) open. Run the [root setup](../README.md) once before the interview. Use one PowerShell window per module or update `PYTHONPATH` between parts.

```powershell
$env:POINTSTAR_PROVIDER = 'mock'
.\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider
.\.venv\Scripts\python.exe -m pip check
```

## 1. Customer support · about 3 minutes

Run these commands from the repository root. The sample refund policy and all generated addresses are fictional.

```powershell
$env:PYTHONPATH = 'part1-customer-support-agent/src'
$demoFolder = Join-Path $env:TEMP ("pointstar-interview-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $demoFolder | Out-Null
$db = Join-Path $demoFolder 'support.sqlite3'

.\.venv\Scripts\python.exe -m customer_support_agent part1-customer-support-agent/data/sample_email.json --database $db
.\.venv\Scripts\python.exe -m customer_support_agent part1-customer-support-agent/data/sample_email.json --database $db

function Invoke-SupportDemo($id, $sender, $body) {
    $inputPath = Join-Path $demoFolder "$id.json"
    @{ message_id = $id; sender = $sender; body = $body } |
        ConvertTo-Json -Compress | Set-Content -LiteralPath $inputPath -Encoding utf8
    .\.venv\Scripts\python.exe -m customer_support_agent $inputPath --database $db
}

Invoke-SupportDemo 'critical' 'critical@example.com' 'Our accounts were compromised.'
1..4 | ForEach-Object {
    Invoke-SupportDemo "contact-$_" 'repeat@example.com' 'Where can I download an invoice?'
}
Invoke-SupportDemo 'refund-gap' 'refund@example.com' 'What is the refund deadline for an unused subscription?'
```

| Scenario | Expected observation |
| --- | --- |
| Approved refund request | `drafted` with `faqs/refunds.md`; approved policy goes into the draft verbatim. |
| Replay | `duplicate` with a null draft. |
| Security incident | `escalated`, `security_breach`, null draft. |
| Four invoice contacts | First three return Billing drafts. The fourth returns `repeat_contact` with a null draft. |
| Unsupported refund deadline | `fallback` directs the customer to human support. |

To show persistence directly, run:

```powershell
.\.venv\Scripts\python.exe -c "import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); print(c.execute('SELECT message_id, reasons FROM human_queue ORDER BY queued_at').fetchall()); c.close()" $db
```

Explain that one SQLite transaction records distinct contact history and queues escalation. Only the clear path loads evidence and initializes the provider. Gemini can select a greeting, and deterministic application code owns the policy text. The pattern matcher can miss new phrasing or flag quoted mentions.

## 2. Web scraper · about 3 minutes

```powershell
$env:PYTHONPATH = 'part2-web-scraper/src'
.\.venv\Scripts\python.exe -m web_scraper.baseline --fixture part2-web-scraper/data/fixtures/simple.html
.\.venv\Scripts\python.exe -m web_scraper --fixture part2-web-scraper/data/fixtures/simple.html --max-words 30
.\.venv\Scripts\python.exe -m web_scraper.benchmark --fixture part2-web-scraper/data/fixtures/benchmark.html --runs 5
.\.venv\Scripts\python.exe -m pytest part2-web-scraper/tests -k "oversized_summary or default_word_limit"
.\.venv\Scripts\python.exe -m web_scraper --url http://127.0.0.1 --max-words 25
```

The baseline output includes navigation and marketing. The improved fixture output omits that boilerplate. The benchmark compares a hypothetical baseline because the supplied assessment had no starter script. On the labeled fixture, the maximum prompt went from 24,905 to 2,727 characters, all 2,183 relevant words were retained, and calls rose from 1 to 10. Explain the trade-off between smaller requests and additional calls. Timings are local mock measurements.

The guardrail test forces oversized provider output. The loopback command deliberately returns a sanitized error with exit code 1. For an optional network demo, use:

```powershell
.\.venv\Scripts\python.exe -m web_scraper --url https://www.iana.org/domains/reserved --max-words 25
```

Explain that URL checks are applied at each redirect, requests and response sizes are bounded, and final words are counted in code. The fixture works if network access, certificate trust, or the external provider fails. JavaScript-only content and authenticated pages are outside the demo.

## 3. Document agent · about 4 minutes

```powershell
$env:PYTHONPATH = 'part3-document-agent/src'
.\.venv\Scripts\python.exe -m streamlit run part3-document-agent/app.py --server.address 127.0.0.1 --browser.gatherUsageStats=false
```

Open the URL printed in PowerShell. Run these turns in order and expand **Agent Execution Trace** after the document and calculator examples.

| Enter or act | Expected observation |
| --- | --- |
| Hi, my name is Aina. | Direct route, name stored, calculator skipped. |
| How do I book a meeting room? | The member portal, cited as `sample_document.md#meeting-rooms`. |
| How long is it? | 60 minutes, using the remembered meeting-room topic. |
| What is my name? | Aina, with a name-read trace. |
| What is (5 + 7.5) / 2? | 6.25 using the calculator with zero Gemini calls. |
| How much are day passes for 3 people? | Retrieves RM 30 per person and calculates RM 90. Trace shows route, retrieval, calculation, and response. |
| Is parking free? | Grounded fallback and no calculator call. |
| Click **New conversation**, then ask “What is my name?” | The new conversation has no remembered name. |

LangGraph uses conditional edges and thread-scoped checkpoints. The calculator accepts a restricted arithmetic grammar. For document arithmetic, the application constructs the expression only after validating the cited numeric evidence. Conversation state is held in process and is lost on restart.

## If live Gemini is unavailable

Phase 6 verified `gemini-3.1-flash-lite`. HTTP 503 occurred during verification and affected scenarios succeeded after a controlled retry. For an interview, switch to `$env:POINTSTAR_PROVIDER = 'mock'` and use the scripted fixtures and chat turns above. Restart Streamlit after switching modes so the new process uses the selected provider. Part 1 and Part 3 have local fallbacks on provider failures. Part 2 reports a sanitized summarization error when its provider fails and the offline fixture remains available.

See the [Part 1 guide](../part1-customer-support-agent/README.md), [Part 2 guide](../part2-web-scraper/README.md), and [Part 3 guide](../part3-document-agent/README.md) for module details.
