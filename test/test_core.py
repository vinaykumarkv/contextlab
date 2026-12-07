from context_lens import create_client
from context_lens.config import settings, upstream_endpoint
from context_lens.tokenizer import token_breakdown


def test_token_breakdown_counts_each_message_category():
    breakdown = token_breakdown(
        [
            {"role": "system", "content": "system instructions"},
            {"role": "user", "content": "user question"},
            {"role": "assistant", "content": "assistant reply"},
            {"role": "tool", "content": "tool output"},
        ],
        tools=[{"type": "function", "function": {"name": "search"}}],
    )

    assert set(breakdown) == {
        "system",
        "tools_schema",
        "user",
        "assistant",
        "tool_output",
    }
    assert all(value > 0 for value in breakdown.values())


def test_upstream_endpoint_accepts_urls_with_or_without_v1(monkeypatch):
    monkeypatch.setattr(settings, "upstream_url", "http://localhost:11434")
    assert upstream_endpoint("chat/completions") == (
        "http://localhost:11434/v1/chat/completions"
    )

    monkeypatch.setattr(settings, "upstream_url", "https://api.openai.com/v1/")
    assert upstream_endpoint("/chat/completions") == (
        "https://api.openai.com/v1/chat/completions"
    )


def test_client_factory_targets_local_proxy():
    client = create_client(api_key="test-key")
    try:
        assert str(client.base_url).rstrip("/") == "http://127.0.0.1:8000/v1"
        assert client.api_key == "test-key"
    finally:
        client.close()
