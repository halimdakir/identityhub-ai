import json

import pytest

from identityhub_ai.classification.ticket_classifier import TicketClassifier
from identityhub_ai.providers.ollama_config import OllamaConfig

httpx = pytest.importorskip("httpx", reason="Ollama transport tests require the optional HTTPX lock")

from identityhub_ai.providers.ollama_provider import OllamaProvider


@pytest.mark.asyncio
async def test_classifies_through_simulated_ollama_chat() -> None:
    policy = "Use LOW for routine hardware issues."
    ticket = "The synthetic laptop has a broken key."
    config = OllamaConfig(port=12345, max_output_tokens=128)
    outgoing: list[httpx.Request] = []

    def reply(request: httpx.Request) -> httpx.Response:
        outgoing.append(request)
        return httpx.Response(
            200,
            json={
                "message": {
                    "role": "assistant",
                    "content": '{"category":"HARDWARE","priority":"LOW","summary":"  Broken key.  "}',
                },
                "done": True,
            },
        )

    provider = OllamaProvider(config, transport=httpx.MockTransport(reply))
    result = await TicketClassifier(provider, company_policy=policy).classify(ticket)

    sent, = outgoing
    assert sent.method == "POST"
    assert str(sent.url) == "http://127.0.0.1:12345/api/chat"
    body = json.loads(sent.content)
    assert body["model"] == config.model
    system, user = body["messages"]
    assert system["role"] == "system"
    assert "Classify the IT support ticket" in system["content"]
    assert policy in system["content"]
    assert ticket not in system["content"]
    assert user == {"role": "user", "content": ticket}
    assert body["stream"] is False
    assert body["format"]["required"] == ["category", "priority", "summary"]
    assert body["format"]["additionalProperties"] is False
    assert body["options"]["num_predict"] == 128
    assert result.model_dump() == {
        "category": "HARDWARE", "priority": "LOW", "summary": "Broken key.",
    }
