import pytest

from identityhub_ai.classification.ticket_classifier import TicketClassifier
from identityhub_ai.classification_limits import ClassificationLimits
from identityhub_ai.errors import InvalidInputError, InvalidModelResponseError, ProviderError
from identityhub_ai.model_request import ModelRequest
from identityhub_ai.providers.fake_provider import FakeProvider


@pytest.mark.asyncio
@pytest.mark.parametrize("ticket", ["  ", "synthetic-ticket-over-limit"])
async def test_invalid_input_fails_before_provider_call(ticket: str) -> None:
    provider = FakeProvider(error_type=ProviderError)
    classifier = TicketClassifier(provider, "Synthetic policy", ClassificationLimits(max_user_input_chars=5))

    with pytest.raises(InvalidInputError) as caught:
        await classifier.classify(ticket)

    assert str(caught.value) == "Ticket classification input is invalid."
    assert provider.call_count == 0


@pytest.mark.asyncio
async def test_provider_failure_propagates_after_one_attempt() -> None:
    provider = FakeProvider(error_type=ProviderError)
    classifier = TicketClassifier(provider, "Synthetic policy")

    with pytest.raises(ProviderError):
        await classifier.classify("Synthetic ticket")

    assert provider.call_count == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("response", [
    "{synthetic-invalid-json",
    "\ud800",
    "[]",
    '{"category":"OTHER","priority":"LOW"}',
    '{"category":"UNKNOWN","priority":"LOW","summary":"ok"}',
    '{"category":"OTHER","priority":"URGENT","summary":"ok"}',
    '{"category":"OTHER","priority":"LOW","summary":" "}',
    '{"category":"OTHER","priority":"LOW","summary":"ok","synthetic-extra":1}',
    '{"category":"OTHER","priority":"LOW","summary":"long"}',
])
async def test_unusable_response_has_fixed_error_after_one_call(response: str) -> None:
    provider = FakeProvider(response)
    limits = ClassificationLimits(max_summary_chars=2)
    classifier = TicketClassifier(provider, "Synthetic policy", limits)

    with pytest.raises(InvalidModelResponseError) as caught:
        await classifier.classify("Synthetic ticket")

    assert str(caught.value) == "Model response is invalid."
    assert caught.value.__suppress_context__
    assert provider.call_count == 1


@pytest.mark.asyncio
async def test_provider_returning_bytes_violates_text_contract() -> None:
    class BytesProvider:
        async def generate(self, request: ModelRequest) -> bytes:
            return b'{"category":"OTHER","priority":"LOW","summary":"ok"}'

    classifier = TicketClassifier(BytesProvider(), "Synthetic policy")
    with pytest.raises(InvalidModelResponseError):
        await classifier.classify("Synthetic ticket")
