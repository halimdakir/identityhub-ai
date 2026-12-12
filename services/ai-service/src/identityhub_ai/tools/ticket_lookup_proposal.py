"""Parse the model's decision about one synthetic ticket lookup."""

import json
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from identityhub_ai.errors import InvalidModelResponseError
from identityhub_ai.tools.ticket_lookup import TicketLookupArguments


_DECISION_CONFIG = ConfigDict(strict=True, frozen=True, extra="forbid", hide_input_in_errors=True)


class TicketLookupProposal(BaseModel):
    model_config = _DECISION_CONFIG

    decision: Literal["lookup_ticket"]
    arguments: TicketLookupArguments


class NoToolDecision(BaseModel):
    model_config = _DECISION_CONFIG

    decision: Literal["no_tool"]


TicketLookupDecision = Annotated[TicketLookupProposal | NoToolDecision, Field(discriminator="decision")]
_DECISION = TypeAdapter(TicketLookupDecision)


def ticket_lookup_decision_schema() -> dict[str, object]:
    """Return the trusted JSON schema for one lookup decision."""
    return _DECISION.json_schema()


def _reject_duplicate_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    fields: dict[str, object] = {}
    for key, value in pairs:
        if key in fields:
            raise ValueError("Duplicate JSON field.")
        fields[key] = value
    return fields


def parse_ticket_lookup_decision(
    response: str, *, max_response_bytes: int = 1024,
) -> TicketLookupDecision:
    """Validate a bounded provider reply and return a typed decision for the caller."""
    if type(max_response_bytes) is not int or max_response_bytes < 1:
        raise ValueError("The response byte limit must be a positive integer.")
    if not isinstance(response, str) or len(response) > max_response_bytes:
        raise InvalidModelResponseError()
    try:
        if len(response.encode("utf-8")) > max_response_bytes:
            raise InvalidModelResponseError()
        fields = json.loads(response, object_pairs_hook=_reject_duplicate_keys)
        return _DECISION.validate_python(fields)
    except (ValueError, RecursionError):
        raise InvalidModelResponseError() from None
