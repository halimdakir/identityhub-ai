import asyncio

import pytest
from pydantic import ValidationError

from identityhub_ai.classification.ticket_classifier import TicketClassifier
from identityhub_ai.errors import ProviderError, ProviderTimeoutError
from identityhub_ai.model_request import ModelRequest
from identityhub_ai.providers.fake_provider import FakeProvider


@pytest.mark.parametrize("seconds", [0, -1, float("inf"), float("nan"), True, "5", None])
def test_invalid_timeout_is_rejected_at_construction(seconds: object) -> None:
    with pytest.raises(ValidationError):
        TicketClassifier(FakeProvider(""), "Synthetic policy", provider_timeout_seconds=seconds)


@pytest.mark.asyncio
@pytest.mark.parametrize("return_late", [False, True])
async def test_expired_deadline_raises_after_one_attempt(return_late: bool) -> None:
    class WaitingProvider:
        calls = 0

        async def generate(self, request: ModelRequest) -> str:
            self.calls += 1
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                if return_late:
                    return '{"category":"OTHER","priority":"LOW","summary":"Late reply"}'
                raise
            raise AssertionError("The test event should never be set")

    provider = WaitingProvider()
    classifier = TicketClassifier(provider, "Synthetic policy", provider_timeout_seconds=0.01)
    async with asyncio.timeout(2):  # Bound the test even if the classifier loses its timer.
        with pytest.raises(ProviderTimeoutError, match=r"^Model provider timed out\.$"):
            await classifier.classify("Synthetic ticket")
    assert provider.calls == 1


@pytest.mark.asyncio
async def test_provider_transport_timeout_before_deadline_is_a_provider_failure() -> None:
    class TransportProvider:
        async def generate(self, request: ModelRequest) -> str:
            raise TimeoutError("synthetic transport detail")

    classifier = TicketClassifier(TransportProvider(), "Synthetic policy", provider_timeout_seconds=5)
    with pytest.raises(ProviderError) as caught:
        await classifier.classify("Synthetic ticket")
    assert type(caught.value) is ProviderError
    assert str(caught.value) == "Model provider failed."
