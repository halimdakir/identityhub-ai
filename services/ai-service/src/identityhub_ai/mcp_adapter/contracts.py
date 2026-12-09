"""Wire contract shared by the ticket lookup client and server."""

from pydantic import BaseModel, ConfigDict, Field

from identityhub_ai.tools.ticket_lookup import TicketLookupResult

LOOKUP_TOOL_NAME = "lookup_ticket"


class TicketLookupLimits(BaseModel):
    """Local client's total deadline and UTF-8 budget for a complete tool result."""

    model_config = ConfigDict(
        strict=True, frozen=True, extra="forbid", revalidate_instances="always", hide_input_in_errors=True,
    )

    timeout_seconds: float = Field(default=5.0, gt=0, allow_inf_nan=False)
    max_result_bytes: int = Field(default=1_024, gt=0)


class TicketLookupResponse(BaseModel):
    """Structured MCP result for a found or unavailable ticket."""

    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)

    ticket: TicketLookupResult | None
