import pytest

from identityhub_ai.errors import InvalidModelResponseError
from identityhub_ai.tools import ticket_lookup_proposal
from identityhub_ai.tools.ticket_lookup_proposal import (
    NoToolDecision,
    TicketLookupProposal,
    parse_ticket_lookup_decision,
)


_LOOKUP = '{"decision":"lookup_ticket","arguments":{"ticket_id":"T-1042"}}'
_NO_TOOL = '{"decision":"no_tool"}'


def test_parses_a_single_lookup_proposal() -> None:
    proposal = parse_ticket_lookup_decision(_LOOKUP)
    assert isinstance(proposal, TicketLookupProposal)
    assert proposal.arguments.ticket_id == "T-1042"


def test_parses_a_no_tool_decision() -> None:
    assert isinstance(parse_ticket_lookup_decision(_NO_TOOL), NoToolDecision)


@pytest.mark.parametrize("response", [
    pytest.param('{"decision":', id="malformed-json"),
    pytest.param('{"decision":"synthetic-unknown-tool"}', id="unknown-tool"),
    pytest.param("{}", id="missing-decision"),
    pytest.param('{"decision":"lookup_ticket"}', id="missing-arguments"),
    pytest.param('{"decision":"lookup_ticket","arguments":{"ticket_id":1042}}', id="invalid-ticket-id"),
    pytest.param(
        '{"decision":"lookup_ticket","arguments":{"ticket_id":"T-1042","tenant_id":"AtlasCo"}}',
        id="forbidden-argument",
    ),
    pytest.param('{"decision":"no_tool","arguments":{}}', id="no-tool-with-arguments"),
    pytest.param(f"[{_LOOKUP},{_LOOKUP}]", id="multiple-calls"),
    pytest.param(_LOOKUP + _LOOKUP, id="trailing-call"),
    pytest.param('{"decision":"lookup_ticket","decision":"no_tool"}', id="duplicate-decision"),
    pytest.param(
        '{"decision":"lookup_ticket","arguments":{"ticket_id":"T-1042","ticket_id":"T-2042"}}',
        id="duplicate-ticket-id",
    ),
    pytest.param("\ud800", id="unencodable-text"),
])
def test_rejects_bad_provider_reply_with_fixed_error(response: str) -> None:
    with pytest.raises(InvalidModelResponseError, match=r"^Model response is invalid\.$"):
        parse_ticket_lookup_decision(response)


def test_accepts_exact_byte_limit_and_rejects_one_byte_over() -> None:
    maximum = len(_NO_TOOL)
    assert isinstance(parse_ticket_lookup_decision(_NO_TOOL, max_response_bytes=maximum), NoToolDecision)
    with pytest.raises(InvalidModelResponseError):
        parse_ticket_lookup_decision(_NO_TOOL + " ", max_response_bytes=maximum)


def test_checks_utf8_byte_length_before_parsing(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail_if_parsed(*args: object, **kwargs: object) -> None:
        pytest.fail("The parser received a reply above the byte limit.")

    monkeypatch.setattr(ticket_lookup_proposal.json, "loads", fail_if_parsed)
    response = _NO_TOOL + "é"
    with pytest.raises(InvalidModelResponseError):
        parse_ticket_lookup_decision(response, max_response_bytes=len(response))


@pytest.mark.parametrize("maximum", [0, -1, True, "1024"])
def test_rejects_invalid_byte_limit(maximum: object) -> None:
    with pytest.raises(ValueError, match=r"^The response byte limit must be a positive integer\.$"):
        parse_ticket_lookup_decision(_NO_TOOL, max_response_bytes=maximum)
