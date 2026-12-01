# PointStar Agentic Architect Challenge

**Candidate:** Ezamirul Syakir bin Shekh Abdul Halim

A Python assessment project covering support-email triage, website summarization, and document question answering. It demonstrates deterministic escalation before drafting, measured extraction and input bounds, and a checkpointed agent that retrieves evidence or calls a calculator only when the request needs it.

[One-page architecture PDF](Architecture-Summary.pdf) · [Architecture notes](docs/architecture.md) · [Interview demo guide](docs/demo-guide.md)

## Assessment objectives

| Part | Implementation |
| --- | --- |
| [1. Customer support agent](part1-customer-support-agent/README.md) | Classifies Billing, Technical, and Feedback emails. SQLite deduplicates deliveries and counts contacts. Critical cases enter a human queue before drafting. Other replies quote approved FAQ or PDF evidence and use a fixed fallback when evidence is insufficient. |
| [2. Web scraping and summarization](part2-web-scraper/README.md) | Fetches public HTML, extracts ordered main content, summarizes bounded chunks, consolidates results, and enforces a final word cap. Includes a hypothetical baseline and reproducible fixture benchmark. The original starter script was absent from the supplied assessment. |
| [3. Document intelligence agent](part3-document-agent/README.md) | Answers from the fictional Cedar Workspace guide with citations. Streamlit exposes LangGraph routes, session memory, and selective arithmetic in an execution trace. |

## Architecture

```mermaid
flowchart TB
    subgraph P1["Part 1 · Customer support"]
        E["Validate inbound JSON"] --> H["SQLite intake, deduplication and seven-day history"]
        H --> G{"Escalation required?"}
        G -->|Yes| Q["Persist human queue entry"]
        G -->|No| C["Classify and retrieve approved FAQ or PDF evidence"]
        C --> D["Cited draft or safe fallback"]
    end
    subgraph P2["Part 2 · Web summarization"]
        U["Public URL or local fixture"] --> F["Bounded fetch and ordered HTML extraction"]
        F --> K["Chunk and summarize"]
        K --> W["Consolidate and enforce word limit"]
    end
    subgraph P3["Part 3 · Document intelligence"]
        S["Streamlit chat"] --> R{"LangGraph route"}
        M["Session checkpoints"] <--> R
        R -->|Document| B["Retrieve section evidence"]
        R -->|Arithmetic| T["Restricted calculator"]
        B -->|Validated inputs if needed| T
        B --> A["Grounded reply and execution trace"]
        T --> A
        R -->|Memory, greeting or fallback| A
    end
    D -.->|Greeting only| P["Shared text provider interface"]
    K -.->|Summarization| P
    R -.->|Optional route selection| P
```

**Stack:** Python 3.11, SQLite, pypdf, urllib3, BeautifulSoup, LangGraph, Streamlit, Google Gen AI SDK, python-dotenv, and pytest.

## Repository structure

```text
.
├── README.md
├── Architecture-Summary.pdf
├── .env.example
├── .gitattributes
├── .gitignore
├── requirements.txt
├── pytest.ini
├── docs/
│   ├── architecture.md
│   └── demo-guide.md
├── pointstar_shared/             # Configuration, logging, provider interface
├── tests/                        # Shared infrastructure tests
├── part1-customer-support-agent/ # CLI, SQLite queue, fictional FAQs and PDF
├── part2-web-scraper/            # CLI, hypothetical baseline, benchmark, HTML fixtures
└── part3-document-agent/        # Streamlit app, LangGraph workflow, sample guide
```

Each part has its own requirements, source, sample data, and tests.

## Install on Windows

Use **Python 3.11** and **PowerShell** from the repository root. Package installation needs internet access. The local demos and tests run without Gemini credentials.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r part1-customer-support-agent/requirements.txt -r part2-web-scraper/requirements.txt -r part3-document-agent/requirements.txt
if (-not (Test-Path -LiteralPath .env)) { Copy-Item .env.example .env }
```

If `py` is unavailable, use `python -m venv .venv` with Python 3.11 on your PATH. On macOS or Linux, use `python3.11 -m venv .venv` and invoke `.venv/bin/python`.

### Provider settings

Process environment variables override the local `.env`. Keep real credentials in local configuration and outside the repository.

| Variable | Meaning |
| --- | --- |
| `POINTSTAR_PROVIDER` | `mock` by default. Set `gemini` for live requests. |
| `POINTSTAR_LOG_LEVEL` | Application log level. Defaults to `INFO`. |
| `GEMINI_API_KEY` | Secret required only in Gemini mode. |
| `GEMINI_MODEL` | Model ID available to your account. Phase 6 verified `gemini-3.1-flash-lite`. |

For offline demos, run `$env:POINTSTAR_PROVIDER = 'mock'`. Part 1 uses a fixed provider response, Part 2 uses deterministic extractive summaries, and Part 3 routes locally. For live demos, configure the key and model in the ignored `.env` and set `$env:POINTSTAR_PROVIDER = 'gemini'` in the demo shell. Use fictional inputs when sending questions or content to Gemini. [Google's API key instructions](https://ai.google.dev/gemini-api/docs/api-key)

## Run the demos

Set the provider as above, then run each block from the repository root.

**Part 1 — Support email CLI**

```powershell
$env:PYTHONPATH = 'part1-customer-support-agent/src'
$db = Join-Path $env:TEMP ("pointstar-demo-" + [guid]::NewGuid() + ".sqlite3")
.\.venv\Scripts\python.exe -m customer_support_agent part1-customer-support-agent/data/sample_email.json --database $db
```

A fresh database returns a cited refund draft from fictional policy data. Replaying the same message against that database returns `duplicate`.

**Part 2 — Web scraper and benchmark**

```powershell
$env:PYTHONPATH = 'part2-web-scraper/src'
.\.venv\Scripts\python.exe -m web_scraper --fixture part2-web-scraper/data/fixtures/simple.html --max-words 30
.\.venv\Scripts\python.exe -m web_scraper.benchmark --fixture part2-web-scraper/data/fixtures/benchmark.html --runs 5
```

A public fetch can also be demonstrated with `--url https://www.iana.org/domains/reserved --max-words 25` instead of the fixture arguments. URL mode needs outbound HTTPS even with the mock provider.

**Part 3 — Document chat**

```powershell
$env:PYTHONPATH = 'part3-document-agent/src'
.\.venv\Scripts\python.exe -m streamlit run part3-document-agent/app.py --server.address 127.0.0.1 --browser.gatherUsageStats=false
```

Open the local URL printed by Streamlit. Ask “How much are day passes for 3 people?” and expand **Agent Execution Trace** to see the cited unit price and the calculator result.

## Verification

```powershell
$env:POINTSTAR_PROVIDER = 'mock'
.\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider
.\.venv\Scripts\python.exe -m pip check
```

**153 tests passed** in both the existing and clean Windows Python 3.11 environments. Tests use local fixtures and doubles without consuming Gemini quota. Streamlit AppTest uses local loopback. Dependency checks found no conflicts.

Live checks verified Gemini greeting selection, website summarization, and document routing with and without arithmetic. IANA's public page was fetched over verified HTTPS and summarized in **20 words** under a **25-word** cap. Two Gemini requests returned HTTP 503 and succeeded on one controlled retry for each affected scenario.

### Controlled fixture benchmark

Five runs on the same labeled fixture used a deterministic mock provider. Character counts include the full serialized prompt.

| Metric | Hypothetical baseline | Improved |
| --- | ---: | ---: |
| Extracted words | 3,335 | 2,183 |
| Labeled relevant words retained | 2,183 | 2,183 |
| Extra words | 1,152 | 0 |
| Largest prompt | 24,905 characters | 2,727 characters |
| Provider calls | 1 | 10 |
| Final summary | 172 words | 117 words |

The largest prompt fell by about **89%** on this fixture. The improved path traded extra extraction work and provider calls for smaller requests and less boilerplate. These measurements are specific to the fixture and mock provider. Live latency, token cost, and sustained load were not measured by the benchmark.

## Security and trade-offs

- **Support:** Escalation is deterministic and runs before knowledge-base or provider setup. Refund facts come only from approved evidence. Phrase matching may miss novel wording, and quoted incident mentions may trigger review.
- **Scraper:** Redirect targets are revalidated and connections are pinned to public addresses. HTTPS verifies certificates and hostnames. Bytes, redirects, model inputs, calls, and final words are bounded. Extraction is heuristic and supports public, server-rendered HTML. Authentication, paywalls, and JavaScript-rendered pages are outside the demo.
- **Document agent:** LangGraph isolates conversations by thread and uses in-process checkpoints. The calculator accepts restricted arithmetic and validates document-derived inputs. Retrieval is tuned to one guide, and session memory is lost on a server restart.
- **Operations:** Application logs record route decisions, source identifiers, errors, and timings without recording credentials or raw emails, document excerpts, questions, or URL query values. External provider availability can vary. Sustained load performance remains unmeasured.
