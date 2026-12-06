"""Data contracts for the read-only synthetic ticket lookup."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field


_TicketId = Annotated[str, Field(pattern=r"^T-[0-9]{4}$", max_length=6)]
TicketStatus = Literal["OPEN", "IN_PROGRESS", "CLOSED"]
_LOOKUP_CONFIG = ConfigDict(
    strict=True, extra="forbid", frozen=True, hide_input_in_errors=True, revalidate_instances="always",
)


class TicketLookupArguments(BaseModel):
    """Fields a tool proposal may supply."""

    model_config = _LOOKUP_CONFIG

    ticket_id: _TicketId


class TicketLookupResult(BaseModel):
    """Fields returned after a permitted ticket lookup succeeds."""

    model_config = _LOOKUP_CONFIG

    ticket_id: _TicketId
    status: TicketStatus
