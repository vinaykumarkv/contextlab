import asyncio
import json

import httpx

import context_lens.main as proxy
from context_lens.config import settings
from context_lens.store import store


def test_tool_call_payload_is_compressed_and_logged(monkeypatch):
    observed = {}
    original_tool_output = (
        "Navigation Menu | Home | About | Careers | Privacy Policy | Terms of Service. "
        "Cookie banner: We use cookies to improve your experience. "
    ) * 120 + "\nFACT: ContextLens reduces prompt bloat by up to 85%."

    async def compress_for_test(content, intent, headers=None):
        return "FACT: ContextLens reduces prompt bloat by up to 85%."

    def upstream_response(request):
        observed["url"] = str(request.url)
        observed["authorization"] = request.headers.get("authorization")
        observed["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "Test response"}}]},
        )

    monkeypatch.setattr(settings, "upstream_url", "https://api.openai.com/v1")
    monkeypatch.setattr(settings, "compress_enabled", True)
    monkeypatch.setattr(settings, "compress_threshold", 500)
    monkeypatch.setattr(proxy, "compress_message", compress_for_test)

    payload = {
        "model": "test-model",
        "stream": False,
        "messages": [
            {"role": "system", "content": "You are a helpful assistant."},
            {"role": "user", "content": "How much does ContextLens reduce prompt bloat?"},
            {
                "role": "assistant",
                "tool_calls": [
                    {
                        "id": "call_1",
                        "type": "function",
                        "function": {
                            "name": "web_search",
                            "arguments": '{"q": "ContextLens"}',
                        },
                    }
                ],
            },
            {
                "role": "tool",
                "tool_call_id": "call_1",
                "content": original_tool_output,
            },
        ],
    }

    async def exercise_app():
        await store.clear()
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(upstream_response)
        ) as upstream_client:
            monkeypatch.setattr(proxy, "client", upstream_client)
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=proxy.app),
                base_url="http://testserver",
            ) as app_client:
                response = await app_client.post(
                    "/v1/chat/completions",
                    headers={"Authorization": "Bearer test-token"},
                    json=payload,
                )
                logs_response = await app_client.get("/api/logs")
        return response, logs_response.json()

    response, logs = asyncio.run(exercise_app())

    assert response.status_code == 200
    assert observed["url"] == "https://api.openai.com/v1/chat/completions"
    assert observed["authorization"] == "Bearer test-token"
    assert observed["body"]["messages"][-1]["content"] != original_tool_output
    assert logs
    assert logs[0]["token_breakdown"]["tool_output"] > 500
    assert logs[0]["saved_tokens"] >= 500
