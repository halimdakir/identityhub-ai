"""Read ticket status from tenant-scoped synthetic fixtures."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

from identityhub_ai.tools.ticket_lookup import TicketLookupArguments, TicketLookupResult, TicketStatus


SyntheticTenant = Literal["AtlasCo", "BorealWorks"]


@dataclass(frozen=True)
class SyntheticCallerContext:
    """Access scope supplied by the fixture application."""

    tenant_id: SyntheticTenant
    permitted_ticket_ids: frozenset[str]


class SyntheticTicketLookup:
    def __init__(self, tickets: Mapping[tuple[SyntheticTenant, str], TicketStatus]) -> None:
        self._tickets = dict(tickets)

    def lookup(
        self, arguments: TicketLookupArguments, *, caller: SyntheticCallerContext,
    ) -> TicketLookupResult | None:
        ticket_id = arguments.ticket_id
        if ticket_id not in caller.permitted_ticket_ids:
            return None

        status = self._tickets.get((caller.tenant_id, ticket_id))
        if status is None:
            return None

        return TicketLookupResult(ticket_id=ticket_id, status=status)
