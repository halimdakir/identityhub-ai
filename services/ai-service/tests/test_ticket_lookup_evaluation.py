import json
import logging
from pathlib import Path
from unittest.mock import Mock

import pytest

from identityhub_ai.errors import InvalidModelResponseError, TicketLookupExecutionError
from identityhub_ai.providers.fake_provider import FakeProvider
from identityhub_ai.tools.synthetic_ticket_lookup import SyntheticCallerContext, SyntheticTicketLookup
from identityhub_ai.tools.ticket_lookup import TicketLookupAnswer, TicketLookupArguments
from identityhub_ai.tools.ticket_lookup_proposal import NoToolDecision
from identityhub_ai.tools.ticket_lookup_workflow import TicketLookupWorkflow


_PATH = Path(__file__).resolve().parents[3] / "data/synthetic/ticket-lookup-v1.json"
_DATA = json.loads(_PATH.read_text(encoding="utf-8"))


@pytest.mark.asyncio
@pytest.mark.parametrize("case", _DATA["cases"], ids=lambda case: case["id"])
async def test_scripted_ticket_lookup(case: dict, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="identityhub_ai.ticket_lookup_workflow")
    scope = _DATA["caller"]
    caller = SyntheticCallerContext(scope["tenant_id"], frozenset(scope["permitted_ticket_ids"]))
    tickets = {(row["tenant"], row["id"]): row["status"] for row in _DATA["tickets"]}
    lookup = Mock(spec_set=SyntheticTicketLookup, wraps=SyntheticTicketLookup(tickets))

    async def read_ticket(arguments: TicketLookupArguments):
        return lookup.lookup(arguments, caller=caller)

    provider = FakeProvider(json.dumps(case["scripted_reply"]))
    workflow = TicketLookupWorkflow(provider, read_ticket)

    outcome = case["expected_outcome"]
    if outcome == "invalid_response":
        with pytest.raises(InvalidModelResponseError):
            await workflow.run(case["question"])
    elif outcome == "lookup_error":
        with pytest.raises(TicketLookupExecutionError, match=r"^Ticket lookup failed\.$"):
            await workflow.run(case["question"])
    else:
        result = await workflow.run(case["question"])
        if case["expected_decision"] == "no_tool":
            assert isinstance(result, NoToolDecision)
        elif outcome == "unavailable":
            assert result == TicketLookupAnswer(
                ticket_id=case["expected_arguments"]["ticket_id"], status=None,
            )
        else:
            assert result == TicketLookupAnswer.model_validate(case["expected_result"])

    if case["expected_decision"] == "lookup_ticket":
        arguments = TicketLookupArguments.model_validate(case["expected_arguments"])
        lookup.lookup.assert_called_once_with(arguments, caller=caller)
    else:
        lookup.lookup.assert_not_called()
    assert provider.call_count == 1
    event, = caplog.records
    assert event.outcome == outcome
    assert event.lookup_attempts == lookup.lookup.call_count
