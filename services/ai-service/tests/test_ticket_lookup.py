import pytest
from pydantic import ValidationError

from identityhub_ai.tools.ticket_lookup import TicketLookupAnswer, TicketLookupArguments, TicketLookupResult


def test_lookup_accepts_one_ticket_id() -> None:
    args = TicketLookupArguments.model_validate_json('{"ticket_id":"T-1042"}')
    assert args.ticket_id == "T-1042"


@pytest.mark.parametrize("values", [
    {},
    {"ticket_id": 1042},
    {"ticket_id": "T-104"},
    {"ticket_id": "T-10420"},
    {"ticket_id": "t-1042"},
    {"ticket_id": "T-1042\n"},
    {"ticket_id": "T-１０４２"},
    {"ticket_id": "T-1042", "tenant_id": "AtlasCo"},
])
def test_rejects_invalid_lookup_arguments(values: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        TicketLookupArguments.model_validate(values)


@pytest.mark.parametrize("status", ["OPEN", "IN_PROGRESS", "CLOSED"])
def test_lookup_result_exposes_only_id_and_status(status: str) -> None:
    values = {"ticket_id": "T-1042", "status": status}
    assert TicketLookupResult.model_validate(values).model_dump() == values


@pytest.mark.parametrize("values", [
    {"ticket_id": "T-1042"},
    {"ticket_id": "T-1042", "status": "UNKNOWN"},
    {"ticket_id": "1042", "status": "OPEN"},
    {"ticket_id": "T-1042", "status": "OPEN", "internal_notes": "synthetic note"},
])
def test_rejects_invalid_lookup_result(values: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        TicketLookupResult.model_validate(values)


@pytest.mark.parametrize("status", ["OPEN", "IN_PROGRESS", "CLOSED"])
def test_answer_text_uses_the_validated_status(status: str) -> None:
    answer = TicketLookupAnswer(ticket_id="T-1042", status=status)
    assert answer.text == f"Ticket T-1042 is {status}."


def test_unavailable_answer_text_does_not_include_a_status() -> None:
    answer = TicketLookupAnswer(ticket_id="T-1042", status=None)
    assert answer.text == "Ticket T-1042 is unavailable."


@pytest.mark.parametrize("values", [
    {},
    {"ticket_id": "1042", "status": "OPEN"},
    {"ticket_id": "T-1042", "status": "UNKNOWN"},
    {"ticket_id": "T-1042", "status": "OPEN", "note": "synthetic note"},
])
def test_rejects_invalid_answers(values: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        TicketLookupAnswer.model_validate(values)
