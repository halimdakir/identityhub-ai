import asyncio
import logging
from unittest.mock import Mock, patch
from uuid import UUID

import pytest

from identityhub_ai.errors import (
    InvalidLookupInputError,
    InvalidModelResponseError,
    ProviderError,
    ProviderTimeoutError,
    TicketLookupExecutionError,
)
from identityhub_ai.model_provider import ModelProvider
from identityhub_ai.model_request import ModelRequest
from identityhub_ai.providers.fake_provider import FakeProvider
from identityhub_ai.tools.synthetic_ticket_lookup import SyntheticCallerContext, SyntheticTicketLookup
from identityhub_ai.tools.ticket_lookup import TicketLookupArguments, TicketLookupResult
from identityhub_ai.tools.ticket_lookup_proposal import NoToolDecision
from identityhub_ai.tools.ticket_lookup_workflow import TicketLookupWorkflow


_LOOKUP = '{"decision":"lookup_ticket","arguments":{"ticket_id":"T-1042"}}'
_CALLER = SyntheticCallerContext("AtlasCo", frozenset({"T-1042", "T-2042"}))
_QUESTION = "What is the status of ticket T-1042?"
_LOGGER = "identityhub_ai.ticket_lookup_workflow"
_PRIVATE_DETAIL = "synthetic-private-diagnostic"


@pytest.fixture
def lookup() -> Mock:
    store = SyntheticTicketLookup({
        ("AtlasCo", "T-1042"): "OPEN",
        ("BorealWorks", "T-2042"): "CLOSED",
    })
    return Mock(spec_set=SyntheticTicketLookup, wraps=store)


@pytest.mark.asyncio
async def test_valid_proposal_dispatches_one_lookup(lookup: Mock) -> None:
    provider = FakeProvider(_LOOKUP)
    result = await TicketLookupWorkflow(provider, lookup).run(_QUESTION, caller=_CALLER)

    assert provider.call_count == 1
    assert provider.last_request is not None
    assert provider.last_request.user_input == _QUESTION
    assert "AtlasCo" not in repr(provider.last_request.model_dump())
    assert "T-2042" not in repr(provider.last_request.model_dump())
    lookup.lookup.assert_called_once_with(TicketLookupArguments(ticket_id="T-1042"), caller=_CALLER)
    assert result == TicketLookupResult(ticket_id="T-1042", status="OPEN")


@pytest.mark.asyncio
async def test_valid_proposal_for_another_tenant_returns_no_data(lookup: Mock) -> None:
    provider = FakeProvider(_LOOKUP.replace("T-1042", "T-2042"))
    result = await TicketLookupWorkflow(provider, lookup).run(_QUESTION, caller=_CALLER)

    assert provider.call_count == 1
    lookup.lookup.assert_called_once_with(TicketLookupArguments(ticket_id="T-2042"), caller=_CALLER)
    assert result is None


@pytest.mark.asyncio
async def test_no_tool_decision_skips_lookup(lookup: Mock) -> None:
    provider = FakeProvider('{"decision":"no_tool"}')
    result = await TicketLookupWorkflow(provider, lookup).run("What are the support hours?", caller=_CALLER)

    assert provider.call_count == 1
    lookup.lookup.assert_not_called()
    assert result == NoToolDecision(decision="no_tool")


@pytest.mark.asyncio
@pytest.mark.parametrize("reply", [
    '{"decision":"unknown_tool"}',
    '{"decision":"lookup_ticket","arguments":{"ticket_id":"T-1042","tenant_id":"BorealWorks"}}',
])
async def test_invalid_proposal_skips_lookup(lookup: Mock, reply: str) -> None:
    provider = FakeProvider(reply)
    workflow = TicketLookupWorkflow(provider, lookup)
    with pytest.raises(InvalidModelResponseError):
        await workflow.run(_QUESTION, caller=_CALLER)

    assert provider.call_count == 1
    lookup.lookup.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize(("stage", "error", "message", "provider_attempts", "lookup_attempts"), [
    ("invalid_input", InvalidLookupInputError, "Ticket lookup input is invalid.", 0, 0),
    ("provider_error", ProviderError, "Model provider failed.", 1, 0),
    ("invalid_response", InvalidModelResponseError, "Model response is invalid.", 1, 0),
    ("lookup_error", TicketLookupExecutionError, "Ticket lookup failed.", 1, 1),
])
async def test_failed_request_reports_safe_outcome_and_attempt_counts(
    lookup: Mock, caplog: pytest.LogCaptureFixture, stage: str, error: type[Exception],
    message: str, provider_attempts: int, lookup_attempts: int,
) -> None:
    caplog.set_level(logging.INFO, logger=_LOGGER)
    provider = Mock(spec_set=ModelProvider)
    provider.generate.return_value = _PRIVATE_DETAIL if stage == "invalid_response" else _LOOKUP
    if stage == "provider_error":
        provider.generate.side_effect = RuntimeError(_PRIVATE_DETAIL)
    if stage == "lookup_error":
        lookup.lookup.side_effect = RuntimeError(_PRIVATE_DETAIL)
    question = " " if stage == "invalid_input" else _QUESTION

    with pytest.raises(error) as caught:
        await TicketLookupWorkflow(provider, lookup).run(question, caller=_CALLER)

    assert str(caught.value) == message
    assert provider.generate.await_count == provider_attempts
    assert lookup.lookup.call_count == lookup_attempts
    record, = caplog.records
    assert record.getMessage() == "ticket_lookup_finished"
    assert record.outcome == stage
    assert record.provider_attempts == provider_attempts
    assert record.lookup_attempts == lookup_attempts
    assert record.elapsed_ms >= 0
    assert UUID(record.request_id).version == 4
    assert record.exc_info is None
    for private_value in (_PRIVATE_DETAIL, _QUESTION, _CALLER.tenant_id, "T-1042"):
        assert private_value not in repr(vars(record))


@pytest.mark.asyncio
@pytest.mark.parametrize("return_late", [False, True])
async def test_provider_deadline_prevents_lookup(
    lookup: Mock, caplog: pytest.LogCaptureFixture, return_late: bool,
) -> None:
    caplog.set_level(logging.INFO, logger=_LOGGER)

    async def stalled_provider(request: ModelRequest) -> str:
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            if return_late:
                return _LOOKUP
            raise
        raise AssertionError("The test event should never be set")

    provider = Mock(spec_set=ModelProvider)
    provider.generate.side_effect = stalled_provider
    workflow = TicketLookupWorkflow(provider, lookup, provider_timeout_seconds=0.01)

    async with asyncio.timeout(2):
        with pytest.raises(ProviderTimeoutError, match=r"^Model provider timed out\.$"):
            await workflow.run(_QUESTION, caller=_CALLER)

    provider.generate.assert_awaited_once()
    lookup.lookup.assert_not_called()
    record, = caplog.records
    assert (record.outcome, record.provider_attempts, record.lookup_attempts) == ("provider_timeout", 1, 0)


@pytest.mark.asyncio
async def test_late_reply_before_timeout_callback_skips_lookup(lookup: Mock) -> None:
    loop = asyncio.get_running_loop()
    clock = Mock(return_value=loop.time())

    async def late_reply(request: ModelRequest) -> str:
        # Time passes during the provider's final step without yielding to the event loop.
        clock.return_value += 2.0
        return _LOOKUP

    provider = Mock(spec_set=ModelProvider)
    provider.generate.side_effect = late_reply
    workflow = TicketLookupWorkflow(provider, lookup, provider_timeout_seconds=1.0)
    with patch.object(loop, "time", clock):
        with pytest.raises(ProviderTimeoutError):
            await workflow.run(_QUESTION, caller=_CALLER)

    provider.generate.assert_awaited_once()
    lookup.lookup.assert_not_called()


@pytest.mark.asyncio
async def test_caller_cancellation_reaches_provider_and_runs_cleanup(
    lookup: Mock, caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger=_LOGGER)
    started = asyncio.Event()
    cleaned_up = asyncio.Event()

    async def stalled_provider(request: ModelRequest) -> str:
        started.set()
        try:
            await asyncio.Event().wait()
        finally:
            cleaned_up.set()
        raise AssertionError("The test event should never be set")

    provider = Mock(spec_set=ModelProvider)
    provider.generate.side_effect = stalled_provider
    workflow = TicketLookupWorkflow(provider, lookup)

    async with asyncio.TaskGroup() as group:
        task = group.create_task(workflow.run(_QUESTION, caller=_CALLER))
        await asyncio.wait_for(started.wait(), timeout=2)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(task, timeout=2)

    assert cleaned_up.is_set()
    provider.generate.assert_awaited_once()
    lookup.lookup.assert_not_called()
    record, = caplog.records
    assert (record.outcome, record.provider_attempts, record.lookup_attempts) == ("cancelled", 1, 0)
