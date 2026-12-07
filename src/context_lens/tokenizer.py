import json
from typing import List, Dict, Any
import tiktoken

# Initialize the cl100k_base encoding (used by OpenAI models)
_encoding = tiktoken.get_encoding("cl100k_base")

def _num_tokens_from_string(text: str) -> int:
    """Return the number of tokens in a string using the selected encoding."""
    return len(_encoding.encode(text))

def _num_tokens_from_object(obj: Any) -> int:
    """Serialize an object to JSON (compact) and count its tokens."""
    json_str = json.dumps(obj, separators=(",", ":"))
    return _num_tokens_from_string(json_str)

def token_breakdown(messages: List[Dict[str, Any]], tools: Any = None) -> Dict[str, int]:
    """Calculate token counts for the five buckets.

    Args:
        messages: List of message dicts from an OpenAI chat completion request.
        tools: The ``tools`` or ``functions`` field from the request body, if any.
    Returns:
        Dict with keys ``system``, ``tools_schema``, ``user``, ``assistant``, ``tool_output``.
    """
    breakdown = {
        "system": 0,
        "tools_schema": 0,
        "user": 0,
        "assistant": 0,
        "tool_output": 0,
    }

    # Count tools/schema tokens once (if provided)
    if tools is not None:
        breakdown["tools_schema"] = _num_tokens_from_object(tools)

    for msg in messages:
        role = msg.get("role")
        content = msg.get("content", "")
        if isinstance(content, list):
            # For tool calls etc., concatenate string parts
            content = " ".join([c.get("text", "") if isinstance(c, dict) else str(c) for c in content])
        token_count = _num_tokens_from_string(str(content))
        if role == "system" or role == "developer":
            breakdown["system"] += token_count
        elif role == "user":
            breakdown["user"] += token_count
        elif role == "assistant":
            breakdown["assistant"] += token_count
        elif role == "tool":
            breakdown["tool_output"] += token_count
        else:
            # Unknown role – treat as user for safety
            breakdown["user"] += token_count
    return breakdown
