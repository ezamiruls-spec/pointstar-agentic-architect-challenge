# Architecture overview

| Part | Data flow | Reliability decision |
| --- | --- | --- |
| Customer support · implemented | Inbound email → escalation checks → human queue or classification → retrieval → reply draft | Deduplicate and queue critical cases in SQLite before loading drafting dependencies. Use approved refund evidence and acknowledge missing evidence. |
| Web scraper · implemented | Public URL or local fixture → bounded fetch → semantic extraction → chunk summaries → bounded consolidation → final word limit | Validate and pin each public destination, meter input and calls, and enforce the output budget in application code. A fixture benchmark compares a hypothetical baseline with the implemented pipeline. |
| Document agent · implemented | Streamlit chat → LangGraph route → selective retrieval, session memory, and calculator → grounded reply and trace | Scope checkpoints by thread, validate model route choices, limit steps and calls, and validate document values before arithmetic. |

The shared text provider interface isolates service-specific calls from workflow logic. Part 1 mock mode uses fixed fixture text, Part 2 mock mode extracts text deterministically, and Part 3 mock mode uses local route selection. The live adapter requires a model and key configured for the user's Gemini account. Application loggers capture decisions and timings while omitting credentials, prompt text, conversation content, email content, and URL queries.

Local text retrieval keeps the source trail easy to inspect. Its main trade-off is lower recall on paraphrased questions. Part 3 uses structured lexical matches to extract supported facts and keeps in-memory checkpoints for the lifetime of each Streamlit session.
