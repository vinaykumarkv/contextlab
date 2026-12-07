<div align="center">

# 🔎 ContextLab

### Prompt telemetry and context compression for LLM applications

See what your agent sends, understand where the context goes, and trim oversized
tool output — through a lightweight, local-first OpenAI-compatible proxy.

![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-async%20proxy-009688?logo=fastapi&logoColor=white)
![License: MIT](https://img.shields.io/badge/License-MIT-6558e8)

</div>

---

ContextLab sits between an application and an OpenAI-compatible model endpoint.
It counts prompt tokens by category, records request latency and compression
savings, and provides a live browser dashboard.

```mermaid
flowchart LR
    A[Your app or agent] -->|OpenAI-compatible /v1 requests| B[ContextLab]
    B -->|Forwarded request| C[Ollama, OpenAI, or compatible API]
    B --> D[Live dashboard and request logs]
```

## What you get

- **Prompt visibility** — token estimates for system, tool schema, user,
  assistant, and tool-output content.
- **Optional compression** — shorten large tool results before forwarding them.
- **Streaming support** — pass through Server-Sent Events responses.
- **Drop-in client helper** — create an OpenAI SDK client pointed at the proxy.
- **Live dashboard** — inspect request volume, token mix, savings, and settings.
- **Local-first by default** — starts with Ollama at `localhost:11434`.

## Quick start

### 1. Install

From a source checkout:

```bash
python -m pip install -e ".[client]"
```

The `client` extra installs the OpenAI Python SDK used by the convenience
factories. To install from PyPI after the package is published:

```bash
python -m pip install "contextlab[client]"
```

The PyPI distribution is named `contextlab`; its Python import package remains
`context_lens`.

### 2. Start the upstream and proxy

For Ollama, start Ollama and make sure the model you plan to use is available.
Then run ContextLab from the project environment:

```bash
uvicorn context_lens.main:app --host 127.0.0.1 --port 8000
```

The default upstream is `http://localhost:11434/v1`. Open
[http://127.0.0.1:8000/](http://127.0.0.1:8000/) to view the dashboard.

### 3. Point your Python app at ContextLab

```python
from context_lens import create_client

client = create_client(api_key="ollama")
response = client.chat.completions.create(
    model="llama3.2",
    messages=[{"role": "user", "content": "What can you help me with?"}],
)

print(response.choices[0].message.content)
```

For async applications, use `create_async_client`:

```python
import asyncio

from context_lens import create_async_client


async def main():
    async with create_async_client(api_key="ollama") as client:
        response = await client.chat.completions.create(
            model="llama3.2",
            messages=[{"role": "user", "content": "Hello"}],
            stream=True,
        )
        async for chunk in response:
            text = chunk.choices[0].delta.content
            if text:
                print(text, end="", flush=True)


asyncio.run(main())
```

Both helpers send requests to `http://127.0.0.1:8000/v1` by default. Pass
`base_url` if your proxy is running at another address.

## Choose an upstream

Set `UPSTREAM_URL` in the **proxy server's environment**. The URL can include
the `/v1` suffix or omit it.

**PowerShell**

```powershell
$env:UPSTREAM_URL = "http://localhost:11434/v1" # Ollama
uvicorn context_lens.main:app --host 127.0.0.1 --port 8000
```

For OpenAI or another hosted provider, set the provider's OpenAI-compatible API
base URL and configure `OPENAI_API_KEY` in the application process. The client
factory reads that variable automatically; alternatively, pass `api_key` to
`create_client`. ContextLab forwards the authorization header to the configured
upstream.

```powershell
$env:UPSTREAM_URL = "https://api.openai.com/v1"
$env:OPENAI_API_KEY = "your-api-key"
uvicorn context_lens.main:app --host 127.0.0.1 --port 8000
```

Keep API keys in environment variables or a secret manager—never commit them.
The upstream must implement the OpenAI-compatible `/v1` API; changing the URL
alone does not make an unrelated API protocol compatible.

## Compression

Compression is off by default. Enable it from the dashboard or configure it with
environment variables before starting the proxy:

| Variable | Default | Description |
| --- | --- | --- |
| `COMPRESS_ENABLED` | `false` | Enable tool-output compression |
| `COMPRESS_THRESHOLD` | `800` | Minimum tool-output tokens to consider |
| `COMPRESS_MODEL` | `phi4-mini:latest` | Model used to summarize tool output |

When compression is enabled, ContextLab sends qualifying tool output to the
configured summarizer. If summarization fails, it uses a short fallback so the
request can continue. Choose a `COMPRESS_MODEL` available from your upstream.

## Dashboard and API

The dashboard at `/` refreshes automatically and includes request totals, token
composition, saved tokens, recent activity, and compression controls.

| Endpoint | Purpose |
| --- | --- |
| `POST /v1/chat/completions` | Profile, optionally compress, and proxy chat completions |
| `GET /v1/models` | Proxy model listing |
| `POST /v1/embeddings` | Proxy embeddings requests |
| `GET /api/logs` | Read recent request logs |
| `DELETE /api/logs` | Clear request history |
| `GET /api/config` | Read current compression configuration |
| `POST /api/config` | Update compression toggle and threshold |

Request history is held in memory and is cleared when the process restarts.
Token counts are estimates using `tiktoken`'s `cl100k_base` encoding.

## Development

```bash
python -m pip install -e ".[client,test]"
python -m pytest -q test
```

GitHub Actions runs the test suite on Python 3.11, 3.12, and 3.13 for pushes and
pull requests.

## Publishing to PyPI

Publishing runs when a GitHub Release is published. Before the first release:

1. Configure a **Trusted Publisher** for the `contextlab` project on PyPI.
   Set the GitHub owner and repository, workflow filename to `publish.yml`, and
   environment name to `pypi`. For a project not yet created on PyPI, configure
   a pending publisher first.
2. Create the matching `pypi` environment in the repository's GitHub settings.
3. Bump `version` in `pyproject.toml`, push the change, then create and publish a
   GitHub Release for that version.

The workflow runs the tests, builds and checks both distributions, then publishes
them using GitHub OIDC. No PyPI API-token secret is required.

## Security note

ContextLab is intended for local development and binds to loopback in the
commands above. Do not expose the proxy or dashboard to an untrusted network
without adding authentication, TLS, and appropriate access controls.
