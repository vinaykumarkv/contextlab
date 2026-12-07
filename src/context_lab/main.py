import json
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx
import tiktoken
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import StreamingResponse, RedirectResponse


from .config import settings, upstream_endpoint
from .store import store, RequestLog
from .tokenizer import token_breakdown
from .compressor import compress_message

# Encoding for token counting (used for per‑message checks)
_encoding = tiktoken.get_encoding("cl100k_base")

app = FastAPI()

# Shared async client for outbound requests
client = httpx.AsyncClient()


_HOP_BY_HOP_HEADERS = {
    "connection",
    "content-length",
    "host",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailer",
    "transfer-encoding",
    "upgrade",
}


def _forward_headers(request: Request) -> Dict[str, str]:
    return {
        name: value
        for name, value in request.headers.items()
        if name.lower() not in _HOP_BY_HOP_HEADERS
    }


@app.post("/v1/chat/completions")
async def chat_completions(request: Request):
    raw_body = await request.body()
    body = json.loads(raw_body)
    # Extract messages and tools schema for token counting
    messages: List[Dict[str, Any]] = body.get("messages", [])
    tools = body.get("tools") or body.get("functions")
    # Initial token breakdown (pre‑compression)
    breakdown = token_breakdown(messages, tools)
    total_prompt_tokens = sum(breakdown.values())

    saved_tokens_total = 0
    headers = _forward_headers(request)
    # Apply compression if enabled
    if settings.compress_enabled:
        for msg in messages:
            if msg.get("role") == "tool" and isinstance(msg.get("content"), str):
                original_content = msg["content"]
                # Token count for this tool message
                original_tokens = len(_encoding.encode(original_content))
                if original_tokens >= settings.compress_threshold:
                    compressed = await compress_message(
                        original_content,
                        intent="",
                        headers=headers,
                    )
                    compressed_tokens = len(_encoding.encode(compressed))
                    # Replace content with compressed version
                    msg["content"] = compressed
                    saved = original_tokens - compressed_tokens
                    if saved > 0:
                        saved_tokens_total += saved
    # Forward the request to upstream (with possibly compressed messages)
    upstream_url = upstream_endpoint("chat/completions")
    start = time.time()
    stream = body.get("stream", False)
    if stream:
        upstream_request = client.build_request(
            "POST",
            upstream_url,
            json=body,
            headers=headers,
            timeout=None,
        )
        try:
            upstream_response = await client.send(upstream_request, stream=True)
        except httpx.RequestError as exc:
            raise HTTPException(
                status_code=502,
                detail="Could not reach the configured upstream.",
            ) from exc

        async def proxy_stream():
            start_stream = time.time()
            try:
                async for chunk in upstream_response.aiter_bytes():
                    yield chunk
            finally:
                await upstream_response.aclose()
                await store.add(
                    RequestLog(
                        timestamp=time.time(),
                        model=body.get("model", "unknown"),
                        token_breakdown=breakdown,
                        latency_ms=(time.time() - start_stream) * 1000,
                        saved_tokens=saved_tokens_total,
                    )
                )

        response_headers = {}
        if "content-type" in upstream_response.headers:
            response_headers["content-type"] = upstream_response.headers["content-type"]
        return StreamingResponse(
            proxy_stream(),
            status_code=upstream_response.status_code,
            headers=response_headers,
        )
    else:
        try:
            resp = await client.post(upstream_url, json=body, headers=headers, timeout=None)
        except httpx.RequestError as exc:
            await store.add(
                RequestLog(
                    timestamp=time.time(),
                    model=body.get("model", "unknown"),
                    token_breakdown=breakdown,
                    latency_ms=(time.time() - start) * 1000,
                    saved_tokens=saved_tokens_total,
                )
            )
            raise HTTPException(
                status_code=502,
                detail="Could not reach the configured upstream.",
            ) from exc

        await store.add(
            RequestLog(
                timestamp=time.time(),
                model=body.get("model", "unknown"),
                token_breakdown=breakdown,
                latency_ms=(time.time() - start) * 1000,
                saved_tokens=saved_tokens_total,
            )
        )
        response_headers = {}
        if "content-type" in resp.headers:
            response_headers["content-type"] = resp.headers["content-type"]
        if "x-request-id" in resp.headers:
            response_headers["x-request-id"] = resp.headers["x-request-id"]
        return Response(
            content=resp.content,
            status_code=resp.status_code,
            headers=response_headers,
        )

# Simple passthrough for other /v1/* endpoints
@app.api_route("/v1/{full_path:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH"])  # type: ignore[misc]
async def proxy_generic(request: Request, full_path: str):
    upstream_url = upstream_endpoint(full_path)
    method = request.method.lower()
    headers = _forward_headers(request)
    body: Optional[Dict[str, Any]] = None
    if method in ("post", "put", "patch"):
        try:
            body = await request.json()
        except Exception:
            body = None
    try:
        resp = await client.request(method.upper(), upstream_url, json=body, headers=headers, timeout=None)
    except httpx.RequestError as exc:
        raise HTTPException(
            status_code=502,
            detail="Could not reach the configured upstream.",
        ) from exc
    response_headers = {}
    if "content-type" in resp.headers:
        response_headers["content-type"] = resp.headers["content-type"]
    return Response(
        content=resp.content,
        status_code=resp.status_code,
        headers=response_headers,
    )

# Graceful shutdown of httpx client
@app.on_event("shutdown")
async def shutdown_event():
    await client.aclose()

from fastapi.staticfiles import StaticFiles

# Mount static files for UI
app.mount(
    "/static",
    StaticFiles(directory=Path(__file__).with_name("static")),
    name="static",
)

# Redirect root to dashboard UI
@app.get("/", response_class=RedirectResponse)
async def root():
    return "/static/index.html"

# API endpoint to get logs
@app.get("/api/logs")
async def get_logs(limit: int = 50):
    return await store.get_latest(limit)

# API endpoint to clear logs
@app.delete("/api/logs")
async def clear_logs():
    await store.clear()
    return {"status": "cleared"}

# API endpoint to get current config
@app.get("/api/config")
async def get_config():
    return {
        "compress_enabled": settings.compress_enabled,
        "compress_threshold": settings.compress_threshold,
        "compress_model": settings.compress_model,
        "upstream_url": settings.upstream_url,
    }

# API endpoint to update config (compression toggle/threshold)
@app.post("/api/config")
async def update_config(payload: Dict[str, Any]):
    if "compress_enabled" in payload:
        settings.compress_enabled = bool(payload["compress_enabled"])
    if "compress_threshold" in payload:
        settings.compress_threshold = int(payload["compress_threshold"])
    return {"compress_enabled": settings.compress_enabled, "compress_threshold": settings.compress_threshold}

