# Part 2 · Website scraping and concise summarization

The assessment refers to a script that fails on complex or long pages. No starter script was supplied. `baseline.py` is a hypothetical implementation created for this assessment. It extracts whole-page text, sends one unbounded prompt, and delegates failures to the caller. It shares the guarded HTTP transport with the improved pipeline so it can be demonstrated safely and both runs use equivalent input.

## Run in Windows PowerShell

From the repository root, with the Python 3.11 environment described in the [root README](../README.md):

```powershell
.\.venv\Scripts\python.exe -m pip install -r part2-web-scraper/requirements.txt
$env:PYTHONPATH = 'part2-web-scraper/src'
$env:POINTSTAR_PROVIDER = 'mock'

.\.venv\Scripts\python.exe -m web_scraper --fixture part2-web-scraper/data/fixtures/simple.html --max-words 30
.\.venv\Scripts\python.exe -m web_scraper --url https://www.iana.org/domains/reserved --max-words 25
.\.venv\Scripts\python.exe -m web_scraper.baseline --fixture part2-web-scraper/data/fixtures/simple.html
.\.venv\Scripts\python.exe -m web_scraper.benchmark --fixture part2-web-scraper/data/fixtures/benchmark.html --runs 5
.\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider
```

Fixture mode with the mock provider needs no network or API key. URL mode needs outbound HTTP access even with the mock provider. Live Gemini generation is optional and uses the shared `POINTSTAR_PROVIDER`, `GEMINI_API_KEY`, and `GEMINI_MODEL` settings. Phase 6 fetched the public IANA page over verified HTTPS and returned 19 words in mock mode and 20 with `gemini-3.1-flash-lite`, both under the 25-word cap. Logs omitted the test query marker. The live summary fit the limit on the first pass. The fixture tests exercise compression and deterministic clipping. The CLI prints the summary to stdout and sanitized status and timing logs to stderr. Expected failures print an `Error:` message and return a nonzero exit code.

Example output for the simple fixture:

> Community reading room The reading room opens on Tuesdays and Thursdays. Visitors may borrow two books for a week. Bring a library card. Return books to the front desk.

## Pipeline and guardrails

1. **Fetch.** Accept public HTTP and HTTPS with standard ports and no URL credentials. Resolve every hop, reject non-public DNS answers, and connect to the validated IP with the original HTTP Host and TLS hostname. There are no automatic redirects, retries, or environment proxies. urllib3 provides a direct connection pool with independent address and certificate hostname settings. Each request uses a 3-second connect timeout and a 5-second read timeout. Allow up to three redirects, require an HTML media type, request identity encoding, and cap the body at 2,000,000 bytes.
2. **Extract.** BeautifulSoup uses Python’s built-in HTML parser. Remove page chrome, hidden content, ads, scripts, and styles. Preserve article-local headings, then prefer the strongest `main` or `role=main` container, followed by `article`, then the cleaned body as a fallback. An iterative traversal preserves content order and avoids visiting nested text twice.
3. **Summarize.** Pack extracted blocks into bounded chunks, splitting oversized blocks at sentence or word boundaries where possible. Generate a summary for each chunk and consolidate in bounded batches. The provider receives JSON-encoded source text with instructions to treat it as untrusted data and has no tool access. Mock mode implements the same provider interface with a deterministic extractive response.
4. **Enforce output length.** Validate the returned summary by counting whitespace-separated words. If it exceeds `--max-words` (default 150) and both input and call budget allow it, attempt one compression call. Otherwise clip deterministically, keeping complete leading sentences when they fit. An empty first answer, provider failure, intermediate-summary overflow, or exhausted consolidation budget returns an explicit error. The pipeline does not return a partial summary as a success when it cannot process the full extracted document.
5. **Observe.** Log processing ID, status, fetch/extraction/summarization times, extracted characters and words, chunk and call counts, largest prompt, final words, and guardrail. Logs omit the source body, query string, and credentials.

`--chunk-chars` defaults to 4,000 and bounds the source text within each request. Prompt instructions and JSON escaping add overhead, so benchmark measurements count the whole serialized prompt. `--max-calls` defaults to 32 and includes section passes, consolidation, and any optional final compression.

## Reproducible benchmark

Measured on Windows with Python 3.11.9, using five passes of the same `benchmark.html` fixture, the same deterministic provider, a 2,400-character source chunk limit for the improved pipeline, and a 150-word final limit. Relevance uses whitespace-token counts compared with the fixture’s independently marked `data-relevant` blocks. Timings are per-stage medians and fetch timing measures a local file read. The provider defaults to a 180-word target for the hypothetical baseline’s unconstrained prompt.

| Metric | Hypothetical baseline | Improved |
|---|---:|---:|
| Extracted characters | 24,881 | 14,516 |
| Extracted words | 3,335 | 2,183 |
| Labeled relevant words retained | 2,183 | 2,183 |
| Extra words | 1,152 | 0 |
| Labeled relevant words missing | 0 | 0 |
| Provider calls | 1 | 10 |
| Largest full prompt, characters | 24,905 | 2,727 |
| Final summary, words | 172 | 117 |
| Median fixture read, ms | 0.637 | 0.490 |
| Median extraction, ms | 2.045 | 4.928 |
| Median summarization, ms | 0.539 | 0.671 |

The baseline spends 1,152 input words on boilerplate and concentrates input in a single large request. The improved pipeline traded more local extraction work and provider calls for less noise and a smaller worst-case request. This small test measures local execution and mock behavior. Live latency, token cost, and model summary quality remain unmeasured. The improved mock result fit the requested budget directly in this run. Tests with deliberately oversized output exercise compression and deterministic clipping.

## Limitations and interview walkthrough

- Only server-rendered public HTML is supported. JavaScript-rendered content, sign-in pages, paywalls, unsupported encodings, and pages that require cookies or browser state can be unavailable or incomplete.
- Semantic extraction is heuristic. Layout conventions, boilerplate inside relevant regions, and deeply irregular markup can affect what is kept. Summarization can lose details even when every extracted chunk is submitted.
- Word counting uses whitespace and works best for languages with whitespace-separated words. Character limits approximate input size independently of model tokenization.
- Prompt instructions and tool isolation reduce the impact of injection, but they do not guarantee that a live model will ignore deceptive page text. Treat summaries as untrusted text.
- Connect and read timeouts apply per request. There is no whole-job deadline and system DNS lookup is subject to the OS resolver. This is a local assessment application. A hosted fetch service should add network egress controls.
- HTTPS requires a certificate chain trusted by Python in the local environment. A Phase 6 attempt against `example.com` failed that trust check and returned a sanitized connection error.

For the interview, run the baseline and improved commands on the same simple fixture to show the boilerplate difference. Run the benchmark to show the request-size and call-count trade-off. Run the guardrail tests to show that the word limit holds even when a provider ignores the prompt:

```powershell
.\.venv\Scripts\python.exe -m pytest part2-web-scraper/tests -k "oversized_summary or default_word_limit"
```
