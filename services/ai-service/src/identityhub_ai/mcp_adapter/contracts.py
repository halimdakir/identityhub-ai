"""Wire contract shared by the ticket lookup client and server."""

from pydantic import BaseModel, ConfigDict

from identityhub_ai.tools.ticket_lookup import TicketLookupResult

LOOKUP_TOOL_NAME = "lookup_ticket"


class TicketLookupResponse(BaseModel):
    """Structured MCP result for a found or unavailable ticket."""

    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)

    ticket: TicketLookupResult | None
