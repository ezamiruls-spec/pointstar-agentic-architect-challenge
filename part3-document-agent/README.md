# Part 3 · Document Intelligence Agent

This Streamlit chat answers questions from the bundled Cedar Workspace member guide, remembers the user’s name and current topic, and uses a calculator when a request needs arithmetic. Each reply displays source references when relevant and an expandable trace of the actual graph actions.

## Install and run on Windows

Run from the repository root with Python 3.11. If needed, create the virtual environment with `py -3.11 -m venv .venv`.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip install -r part3-document-agent/requirements.txt
$env:PYTHONPATH = 'part3-document-agent/src'
$env:POINTSTAR_PROVIDER = 'mock'
.\.venv\Scripts\python.exe -m streamlit run part3-document-agent/app.py --server.address 127.0.0.1 --browser.gatherUsageStats=false
```

Open the local URL printed by Streamlit. Mock mode uses deterministic application routing and requires no API key. In live mode, configure `POINTSTAR_PROVIDER=gemini`, `GEMINI_API_KEY`, and `GEMINI_MODEL` in your local environment or `.env`. The process environment takes precedence over `.env`. Gemini can receive the current question when a document route is eligible. Use sample data for demonstrations. The application does not send retrieved document text, the stored name field, or prior turns. Phase 6 verified the document and document-calculator routes with `gemini-3.1-flash-lite`. The opening-hours request initially returned HTTP 503 and used the local route, then succeeded on one controlled retry. Direct arithmetic completed locally with zero provider calls.

## How the agent works

| Step | Behavior |
| --- | --- |
| Route | The LangGraph route node distinguishes direct conversation, name recall, a document question, direct arithmetic, document-based arithmetic, and fallback. Mock mode uses local intent rules and resolves ambiguous requests to fallback. |
| Optional Gemini selection | For eligible document requests, Gemini can select one locally authorized route and intent or abstain. The application validates the exact JSON keys and allowed values. It accepts no tool arguments or prose from the provider. Invalid selections and provider errors revert to a validated local choice or the safe fallback. |
| Retrieve | Read up to 32 KiB of local UTF-8 Markdown and split it at headings. Match intent-specific fact patterns to complete sentences within the relevant section. Answers quote retrieved sentences and cite the filename plus heading anchor. Conflicting or missing matches are withheld. For one small, fixed guide, lexical matching is easy to inspect and avoids a vector database and embedding calls. |
| Calculate | Direct arithmetic must match a bounded expression grammar. The calculator uses a restricted Python AST and Decimal arithmetic with size, depth, and magnitude limits. For day-pass totals, the graph retrieves and validates the per-person price, then builds the multiplication itself using a locally validated headcount. |
| Respond | Emit a grounded excerpt, a formatted calculator result, a template for conversational turns, or the insufficient-evidence fallback. The execution trace shows the selected route, nodes visited, sources, memory operations, calculator expression and outcome, provider calls, duration, and final status. |

The graph follows conditional edges. A simple question takes `route → retrieve → respond`, while a day-pass total takes `route → retrieve → calculate → respond`. Retrieval without a valid unit price skips the calculator. There are no loops. The application limits requests to 800 characters, caps execution at six graph steps and one model call per turn, and allows at most one calculator invocation.

## Session memory and safe operation

- Streamlit keeps a per-session graph instance and random thread ID. LangGraph's in-memory checkpointer retains the user’s name and the last supported topic. The graph clears the raw question from its final state. The UI retains the latest 16 chat messages, and an individual conversation accepts at most 100 processed turns before a reset is required.
- **New conversation** deletes that thread's checkpoints, clears chat history, and generates a fresh thread ID. In-memory checkpoints are lost on a server restart. Ordinary Streamlit reruns reuse the current thread and render existing replies without invoking the graph again.
- The document is treated as untrusted data. Only matched excerpts are displayed and none can grant tool permissions. Model routing is constrained by local options, so user text cannot grant new capabilities. Prompt instructions alone do not establish grounding.
- Logs carry an opaque processing ID, hashed thread ID, route, sources, tool outcome, call and step counts, duration, final status, and sanitized error type. They omit raw questions, user names, model prompts, expressions, document excerpts, and credentials. The session’s trace intentionally displays its calculator expression and result.

## Interview demo

The following examples were run in mock mode against the bundled guide. They use one conversation until the reset.

| Turn | Enter | Observed reply or excerpt | Observed trace |
| --- | --- | --- | --- |
| 1 | Hi, my name is Aina. | Nice to meet you, Aina. | `direct`, `route → respond`, `name_updated` |
| 2 | How do I book a meeting room? | Members can reserve a meeting room through the member portal. | `document`, `route → retrieve → respond`, `sample_document.md#meeting-rooms` |
| 3 | How long is it? | A standard booking lasts 60 minutes. | `document`, `previous_topic_read`, `sample_document.md#meeting-rooms` |
| 4 | What is my name? | You told me your name is Aina. | `memory`, `name_read` |
| 5 | What is (5 + 7.5) / 2? | (5 + 7.5) / 2 = 6.25 | `calculator`, `route → calculate → respond`, result `6.25` |
| 6 | How much are day passes for 3 people? | For 3 day passes, the total is RM 90. A day pass costs RM 30 per person. | `document_calculator`, `route → retrieve → calculate → respond`, `sample_document.md#day-passes`, `30 * 3` → `90` |
| 7 | When do you open? | The workspace opens Monday through Friday from 8:00 AM to 6:00 PM and closes on public holidays. | `document`, `sample_document.md#opening-hours`, calculator `not_called` |
| 8 | Is parking free? | I couldn't verify that in the Cedar Workspace guide. | `fallback`, `route → respond`, status `fallback` |
| 9 | Click **New conversation**, then ask “What is my name?” | You haven't told me your name in this conversation. | Cleared thread, followed by a memory read in the new thread |

Representative recorded durations were 2.07 ms for turn 3 and 3.20 ms for turn 6. Both had zero provider calls and status `ok`. Timing varies between runs.

## Tests and scope

```powershell
.\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider
.\.venv\Scripts\python.exe -m pip check
```

The offline suite covers document input errors, paraphrases, citations, unknown questions, checkpoint isolation and reset, arithmetic limits and injection attempts, selective tool use, step and provider limits, model-route rejection, provider-error recovery, and sanitized logs. Streamlit AppTest covers startup, chat rendering, reruns, bounded display history, and reset. On Windows, AppTest's event loop requires permission to use local loopback sockets.

Retrieval is tuned to the bundled guide’s section names and supported facts. Unexpected paraphrases, multi-topic requests, and more complex document calculations can fall back. The app runs locally with process memory and provides no persistent user accounts or conversation storage.
