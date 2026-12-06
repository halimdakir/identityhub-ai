import pytest

from identityhub_ai.tools.synthetic_ticket_lookup import (
    SyntheticCallerContext,
    SyntheticTenant,
    SyntheticTicketLookup,
)
from identityhub_ai.tools.ticket_lookup import TicketLookupArguments, TicketLookupResult, TicketStatus


@pytest.fixture
def lookup() -> SyntheticTicketLookup:
    return SyntheticTicketLookup({
        ("AtlasCo", "T-1042"): "OPEN",
        ("AtlasCo", "T-1043"): "IN_PROGRESS",
        ("BorealWorks", "T-1042"): "CLOSED",
        ("BorealWorks", "T-2042"): "IN_PROGRESS",
    })


@pytest.mark.parametrize(("tenant", "status"), [
    ("AtlasCo", "OPEN"),
    ("BorealWorks", "CLOSED"),
])
def test_same_ticket_id_resolves_within_callers_tenant(
    lookup: SyntheticTicketLookup, tenant: SyntheticTenant, status: TicketStatus,
) -> None:
    arguments = TicketLookupArguments(ticket_id="T-1042")
    caller = SyntheticCallerContext(tenant, frozenset({"T-1042"}))
    assert lookup.lookup(arguments, caller=caller) == TicketLookupResult(ticket_id="T-1042", status=status)


@pytest.mark.parametrize("ticket_id", [
    pytest.param("T-1043", id="same-tenant-without-permission"),
    pytest.param("T-2042", id="other-tenant-with-permitted-id"),
    pytest.param("T-9999", id="missing-with-permitted-id"),
])
def test_forbidden_or_missing_tickets_return_no_data(
    lookup: SyntheticTicketLookup, ticket_id: str,
) -> None:
    caller = SyntheticCallerContext("AtlasCo", frozenset({"T-1042", "T-2042", "T-9999"}))
    assert lookup.lookup(TicketLookupArguments(ticket_id=ticket_id), caller=caller) is None
