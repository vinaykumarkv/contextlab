import asyncio

import httpx

import context_lens.main as proxy
from context_lens.config import settings


def test_streaming_response_preserves_sse_body_and_status(monkeypatch):
    received = {}

    def upstream_response(request):
        received["url"] = str(request.url)
        received["authorization"] = request.headers.get("authorization")
        return httpx.Response(
            200,
            headers={"content-type": "text/event-stream"},
            content=b"data: test-chunk\n\n",
        )

    monkeypatch.setattr(settings, "upstream_url", "http://localhost:11434/v1")

    async def exercise_app():
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(upstream_response)
        ) as upstream_client:
            monkeypatch.setattr(proxy, "client", upstream_client)
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=proxy.app),
                base_url="http://testserver",
            ) as app_client:
                return await app_client.post(
                    "/v1/chat/completions",
                    headers={"Authorization": "Bearer stream-token"},
                    json={
                        "model": "test-model",
                        "stream": True,
                        "messages": [{"role": "user", "content": "hello"}],
                    },
                )

    response = asyncio.run(exercise_app())

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.content == b"data: test-chunk\n\n"
    assert received["url"] == "http://localhost:11434/v1/chat/completions"
    assert received["authorization"] == "Bearer stream-token"
