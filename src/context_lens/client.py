"""Client factories for connecting applications to the local ContextLens proxy."""

from __future__ import annotations

import os
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from openai import AsyncOpenAI, OpenAI

PROXY_BASE_URL = "http://127.0.0.1:8000/v1"


def create_client(
    *,
    api_key: str | None = None,
    base_url: str = PROXY_BASE_URL,
    **kwargs: Any,
) -> OpenAI:
    """Create an OpenAI-compatible synchronous client pointed at ContextLens."""
    try:
        from openai import OpenAI
    except ImportError as exc:
        raise ImportError(
            "The client factory requires the OpenAI SDK; install context-lens[client]."
        ) from exc

    return OpenAI(
        api_key=api_key if api_key is not None else os.getenv("OPENAI_API_KEY", "ollama"),
        base_url=base_url,
        **kwargs,
    )


def create_async_client(
    *,
    api_key: str | None = None,
    base_url: str = PROXY_BASE_URL,
    **kwargs: Any,
) -> AsyncOpenAI:
    """Create an OpenAI-compatible asynchronous client pointed at ContextLens."""
    try:
        from openai import AsyncOpenAI
    except ImportError as exc:
        raise ImportError(
            "The client factory requires the OpenAI SDK; install context-lens[client]."
        ) from exc

    return AsyncOpenAI(
        api_key=api_key if api_key is not None else os.getenv("OPENAI_API_KEY", "ollama"),
        base_url=base_url,
        **kwargs,
    )
