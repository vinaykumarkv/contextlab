# AGENTS.md — ContextLens (LLM Context Profiler & Firewall Proxy)

## 1. Project Overview
**ContextLens** is a lightweight, local-first HTTP reverse proxy that sits between any AI agent/client (Ollama, OpenAI SDK, LangChain, CrewAI, Cursor) and an upstream LLM endpoint (`http://localhost:11434/v1` or `https://openai.com`).

It solves two core problems for AI agent developers:
1. **Context Observability (Profiler):** Intercepts every `/v1/chat/completions` request, calculates exact token usage broken down by category (`system`, `tools_schema`, `user`, `assistant`, `tool_output`), and displays a live visual breakdown ("Chrome DevTools for Prompts").
2. **Context Bloat Compression (Firewall):** Optionally intercepts oversized `role: "tool"` messages (e.g., raw web search results or API dumps > 1,000 tokens) and compresses them using a fast local small language model (e.g., `qwen2.5:1.5b` via Ollama) before forwarding the cleaned payload to the primary LLM.

---

## 2. Tech Stack & Architecture
- **Language:** Python 3.11+
- **Web Framework:** `FastAPI` + `uvicorn` (async streaming & transparent proxying)
- **HTTP Client:** `httpx` (for forwarding requests and handling Server-Sent Events / `stream=True`)
- **Tokenization:** `tiktoken` (`cl100k_base` encoding as universal fast estimator)
- **Storage:** In-memory ring buffer (`collections.deque(maxlen=200)`) + optional SQLite (`aiosqlite`) for persisting session logs
- **Frontend UI:** Single-file static HTML (`static/index.html`) using Tailwind CSS (CDN) and Chart.js / vanilla JS—no heavy build step required for the 1-day MVP.

### Directory Structure
```text
context-lens/
├── AGENTS.md               # This specification file
├── pyproject.toml          # Dependencies: fastapi, uvicorn, httpx, tiktoken, pydantic
├── .github/
│   └── workflows/
│       └── ci.yml          # Run tests on pushes and pull requests
├── src/
│   ├── context_lens/
│   │   ├── __init__.py
│   │   ├── main.py         # FastAPI app and routes (/v1/*, /api/logs, /ui)
│   │   ├── config.py       # Env vars & runtime toggles
│   │   ├── tokenizer.py    # Token counting and breakdown
│   │   ├── compressor.py   # Tool-output compression
│   │   ├── store.py        # In-memory request log store
│   │   └── static/
│   │       └── index.html  # Live dashboard
│   └── main.py             # Legacy ``src.main:app`` compatibility entrypoint
└── test/
    ├── test_agent.py       # Mocked compression and logging integration test
    ├── test_core.py        # Tokenizer, config URL, and client factory tests
    └── test_streaming.py   # SSE passthrough test
```

---

## 3. Core Functional Requirements

### A. Transparent OpenAI/Ollama Proxy (`/v1/chat/completions`)
- Must accept standard OpenAI-compatible `POST /v1/chat/completions` JSON payloads.
- Must forward all headers (including `Authorization`) and body parameters untouched (unless compression modifies a `tool` message).
- **Critical:** Must seamlessly support both `stream: false` (standard JSON response) and `stream: true` (`text/event-stream` SSE passthrough using `httpx` streaming) without buffering or breaking chunks.
- Also pass through `GET /v1/models` and `POST /v1/embeddings` directly to `UPSTREAM_URL`.

### B. Token Breakdown Engine (`src/tokenizer.py`)
For every incoming chat completion payload, compute token counts across 5 distinct buckets:
1. `system`: All messages with `role == "system"` or `role == "developer"`.
2. `tools_schema`: Serialized JSON of the `tools` or `functions` array passed in the request.
3. `user`: All messages with `role == "user"`.
4. `assistant`: All messages with `role == "assistant"` (including `tool_calls`).
5. `tool_output`: All messages with `role == "tool"`.

Return a structured `TokenBreakdown` object containing raw counts, percentages, and a `bloat_warning: bool` flag (triggered when `tool_output` or `tools_schema` exceeds 50% of total prompt tokens).

### C. Context Firewall / Compressor (`src/compressor.py`)
- Controlled via runtime toggle (`COMPRESS_ENABLED: bool`, default `False`, toggleable via `POST /api/config` from the UI).
- **Trigger Rule:** Inspect messages in the incoming payload. If `role == "tool"` AND `token_count > COMPRESS_THRESHOLD` (default `800` tokens) AND it is not already tagged as compressed:
  - Extract the most recent `user` message as the `intent_query`.
  - Call a fast local summarizer model (`COMPRESS_MODEL`, default `qwen2.5:1.5b` at `http://localhost:11434/v1/chat/completions`) with a strict extraction prompt:
    > *"Extract ONLY the facts, numbers, URLs, and entities from the following tool output that directly help answer the user's goal. Strip all HTML/JSON boilerplate, navigation noise, and irrelevant filler. Keep output concise and factual."*
  - Replace `message["content"]` with the compressed text if `compressed_tokens < original_tokens * 0.8`.
  - Record `original_tokens` and `saved_tokens` in the request log.
- **Fail-Safe:** If the compressor model times out (> 5 seconds) or errors, fall back gracefully to the original uncompressed message so the agent never crashes.

### D. Observability API & Live Dashboard (`/ui`)
- `GET /api/logs`: Returns the latest 50 captured requests with timestamp, model name, token breakdown across the 5 buckets, latency (ms), and tokens saved by compression.
- `POST /api/config`: Allows toggling `compress_enabled` and adjusting `compress_threshold` live from the browser UI.
- `DELETE /api/logs`: Clears captured history.
- `GET /ui`: Serves `static/index.html` featuring:
  - Top KPI cards: **Total Requests**, **Total Prompt Tokens**, **Tokens Saved (%)**, **Biggest Bloat Source**.
  - Stacked horizontal bar chart per request showing the 5 token buckets (`system`, `tools_schema`, `user`, `assistant`, `tool_output`).
  - Expandable request inspector showing raw vs. compressed tool payloads.
  - Auto-polling every 2 seconds (or SSE push) so developers see agent loops live.

---

## 4. Coding Conventions & Guardrails for AI Coding Agents
1. **Zero Friction Setup:** Keep dependencies minimal. Do not introduce Redis, Postgres, Docker, or Node/React build pipelines for the MVP. After installing the project (`pip install -e .`), run `uvicorn context_lens.main:app --port 8000`. The legacy `uvicorn src.main:app --port 8000` path remains supported from the project root.
2. **Never Break Streaming:** When `body.get("stream") is True`, yield raw SSE bytes immediately from `httpx.AsyncClient.stream()` using FastAPI's `StreamingResponse`.
3. **Preserve Original Prompt Semantics:** Never alter `system`, `user`, or `assistant` messages during compression—only compress `role == "tool"` messages, and never compress the *same* tool message twice across multi-turn loops (cache compressed outputs by SHA-256 hash of `content + intent_query`).
4. **Type Hints & Pydantic:** Use strict Pydantic v2 models for internal log records and config endpoints.
5. **Non-Blocking Logging:** Token counting and saving to the in-memory store should add `< 5ms` overhead to un-compressed requests.

---

## 5. Using ContextLens from an Application
Install the optional OpenAI-compatible client support with `pip install -e ".[client]"`.
Start the proxy, then create a client in the application:

```python
from context_lens import create_client

client = create_client(api_key="ollama")
response = client.chat.completions.create(
    model="llama3.2",
    messages=[{"role": "user", "content": "Hello"}],
)
```

`create_async_client` is available for async applications. Both factories target
`http://127.0.0.1:8000/v1` by default; pass `base_url` to use a remote proxy.
Configure the proxy's upstream in `src/context_lens/config.py` by changing
`UPSTREAM_URL`, or set the `UPSTREAM_URL` environment variable. Use an
OpenAI-compatible API base URL, with or without a trailing `/v1` path. The default
is Ollama at `http://localhost:11434/v1`.

## 6. Automated Tests
Install the test dependencies and run the suite locally:

```shell
pip install -e ".[client,test]"
python -m pytest -q test
```

GitHub Actions runs the same tests on Python 3.11, 3.12, and 3.13 for every push
and pull request.

## 7. Build & Verification Checklist (1-Day Milestone)
- [ ] **Step 1:** Initialize `pyproject.toml` and `src/context_lens/config.py` with defaults pointing to Ollama (`http://localhost:11434/v1`).
- [ ] **Step 2:** Implement `src/context_lens/tokenizer.py` and verify accurate bucket counts with unit tests on sample tool-calling payloads.
- [ ] **Step 3:** Implement `src/context_lens/main.py` transparent proxy and verify both streaming and non-streaming `ollama` / `openai` Python SDK calls succeed when `base_url="http://localhost:8000/v1"`.
- [ ] **Step 4:** Implement `src/context_lens/compressor.py` with SHA-256 caching and timeout fallback.
- [ ] **Step 5:** Build `static/index.html` dashboard and verify live stacked token bars and compression toggle work end-to-end.
