import json

import pytest

from identityhub_ai.classification.ticket_classification import TicketClassification
from identityhub_ai.classification.ticket_classifier import TicketClassifier
from identityhub_ai.providers.ollama_config import OllamaConfig
from identityhub_ai.tools.ticket_lookup import TicketLookupAnswer, TicketLookupArguments, TicketLookupResult
from identityhub_ai.tools.ticket_lookup_proposal import ticket_lookup_decision_schema
from identityhub_ai.tools.ticket_lookup_workflow import TicketLookupWorkflow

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
    assert body["format"] == TicketClassification.model_json_schema()
    assert body["options"]["num_predict"] == 128
    assert result.model_dump() == {
        "category": "HARDWARE", "priority": "LOW", "summary": "Broken key.",
    }


@pytest.mark.asyncio
async def test_uses_a_trusted_lookup_schema_for_the_model_selected_workflow() -> None:
    schema = ticket_lookup_decision_schema()
    expected_schema = ticket_lookup_decision_schema()
    outgoing: list[httpx.Request] = []

    def reply(request: httpx.Request) -> httpx.Response:
        outgoing.append(request)
        return httpx.Response(
            200,
            json={
                "message": {
                    "content": '{"decision":"lookup_ticket","arguments":{"ticket_id":"T-1042"}}',
                },
            },
        )

    provider = OllamaProvider(OllamaConfig(), response_schema=schema, transport=httpx.MockTransport(reply))
    schema.clear()  # The provider keeps a trusted snapshot, not the caller's mutable object.

    async def read_ticket(arguments: TicketLookupArguments) -> TicketLookupResult:
        assert arguments == TicketLookupArguments(ticket_id="T-1042")
        return TicketLookupResult(ticket_id="T-1042", status="OPEN")

    result = await TicketLookupWorkflow(provider, read_ticket).run(
        "What is the status of ticket T-1042?",
    )

    sent, = outgoing
    body = json.loads(sent.content)
    assert body["format"] == expected_schema
    assert result == TicketLookupAnswer(ticket_id="T-1042", status="OPEN")
    assert result.text == "Ticket T-1042 is OPEN."
