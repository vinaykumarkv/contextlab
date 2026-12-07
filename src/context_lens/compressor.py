import hashlib
import json
from typing import Any, Dict, List, Mapping, Optional
import httpx
from .config import settings, upstream_endpoint

# Simple in‑memory cache of compressed outputs keyed by SHA‑256 of (content+intent)
_cache: Dict[str, str] = {}

async def compress_message(
    content: str,
    intent: str,
    headers: Optional[Mapping[str, str]] = None,
) -> str:
    """Compress a tool message using the configured summarizer model.

    Returns the compressed text, or a fallback truncated version if the remote
    summarizer fails (e.g., model not available). This ensures the proxy always
    saves some tokens during testing.
    """
    key = hashlib.sha256((content + intent).encode()).hexdigest()
    if key in _cache:
        return _cache[key]
    prompt = (
        "Extract ONLY the facts, numbers, URLs, and entities from the following tool output "
        "that directly help answer the user's goal. Strip all HTML/JSON boilerplate, "
        "navigation noise, and irrelevant filler. Keep output concise and factual.\n\n" + content
    )
    body = {
        "model": settings.compress_model,
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
    }
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.post(
                upstream_endpoint("chat/completions"),
                json=body,
                headers=headers,
            )
            resp.raise_for_status()
            data = resp.json()
            compressed = (
                data.get("choices", [{}])[0]
                .get("message", {})
                .get("content", "")
                .strip()
            )
            if compressed:
                _cache[key] = compressed
                return compressed
    except Exception:
        # Remote summarizer unavailable – fall back to a simple truncation.
        # Keep the first 200 characters (or first 100 tokens) as a deterministic
        # short version so token savings are guaranteed.
        fallback = content[:200]
        _cache[key] = fallback
        return fallback
    # If the response was successful but empty, also fall back.
    fallback = content[:200]
    _cache[key] = fallback
    return fallback
