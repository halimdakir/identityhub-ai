import asyncio
import logging
from uuid import UUID

import pytest

from identityhub_ai.classification.ticket_classifier import TicketClassifier
from identityhub_ai.errors import (
    InvalidInputError,
    InvalidModelResponseError,
    ProviderError,
    ProviderTimeoutError,
)
from identityhub_ai.model_request import ModelRequest
from identityhub_ai.providers.fake_provider import FakeProvider


_LOGGER = "identityhub_ai.ticket_classifier"
_POLICY = "synthetic-policy-marker"
_TICKET = "synthetic-ticket-marker"
_REPLY = "synthetic-response-marker"


def _assert_safe_event(record: logging.LogRecord, outcome: str, attempts: int) -> None:
    assert record.getMessage() == "ticket_classification_finished"
    assert record.outcome == outcome
    assert record.provider_attempts == attempts
    assert record.elapsed_ms >= 0
    assert UUID(record.request_id).version == 4
    assert record.exc_info is None
    assert record.stack_info is None
    for marker in (_POLICY, _TICKET, _REPLY):
        assert marker not in repr(vars(record))


@pytest.mark.asyncio
async def test_success_emits_one_event_per_classification(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger=_LOGGER)
    provider = FakeProvider(f'{{"category":"OTHER","priority":"LOW","summary":"{_REPLY}"}}')
    classifier = TicketClassifier(provider, _POLICY)

    # Calling the same instance twice must produce two independent request IDs.
    for _ in range(2):
        assert (await classifier.classify(_TICKET)).summary == _REPLY

    first, second = caplog.records
    _assert_safe_event(first, "success", 1)
    _assert_safe_event(second, "success", 1)
    assert first.request_id != second.request_id


@pytest.mark.asyncio
@pytest.mark.parametrize(("ticket", "error", "outcome", "attempts"), [
    (" ", InvalidInputError, "invalid_input", 0),
    (_TICKET, InvalidModelResponseError, "invalid_response", 1),
    (_TICKET, ProviderError, "provider_error", 1),
    (_TICKET, ProviderTimeoutError, "provider_timeout", 1),
    (_TICKET, RuntimeError, "unexpected_error", 1),
])
async def test_failure_logs_safe_outcome_and_propagates_error(
    caplog: pytest.LogCaptureFixture, ticket: str, error: type[Exception],
    outcome: str, attempts: int,
) -> None:
    caplog.set_level(logging.INFO, logger=_LOGGER)

    class SyntheticProvider:
        async def generate(self, request: ModelRequest) -> str:
            if issubclass(error, ProviderError):
                raise error()
            if error is RuntimeError:
                raise RuntimeError(_REPLY)
            return _REPLY

    with pytest.raises(error) as caught:
        await TicketClassifier(SyntheticProvider(), _POLICY).classify(ticket)

    assert type(caught.value) is error
    record, = caplog.records
    _assert_safe_event(record, outcome, attempts)


@pytest.mark.asyncio
async def test_cancellation_logs_safe_outcome(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger=_LOGGER)

    class CancelledProvider:
        async def generate(self, request: ModelRequest) -> str:
            raise asyncio.CancelledError(_REPLY)

    with pytest.raises(asyncio.CancelledError):
        await TicketClassifier(CancelledProvider(), _POLICY).classify(_TICKET)

    record, = caplog.records
    _assert_safe_event(record, "cancelled", 1)
