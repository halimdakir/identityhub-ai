from unittest.mock import Mock

import pytest

from identityhub_ai.errors import InvalidModelResponseError
from identityhub_ai.fake_provider import FakeProvider
from identityhub_ai.synthetic_ticket_lookup import SyntheticCallerContext, SyntheticTicketLookup
from identityhub_ai.ticket_lookup import TicketLookupArguments, TicketLookupResult
from identityhub_ai.ticket_lookup_proposal import NoToolDecision
from identityhub_ai.ticket_lookup_workflow import TicketLookupWorkflow


_LOOKUP = '{"decision":"lookup_ticket","arguments":{"ticket_id":"T-1042"}}'
_CALLER = SyntheticCallerContext("AtlasCo", frozenset({"T-1042", "T-2042"}))
_QUESTION = "What is the status of ticket T-1042?"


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
