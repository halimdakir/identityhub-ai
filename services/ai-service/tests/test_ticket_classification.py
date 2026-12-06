import pytest
from pydantic import ValidationError

from identityhub_ai.classification.ticket_classification import TicketClassification


DATA = {
    "category": "NETWORK",
    "priority": "LOW",
    "summary": "The synthetic laptop cannot connect to Wi-Fi.",
}


@pytest.mark.parametrize(
    "category", ["NETWORK", "AUTHENTICATION", "HARDWARE", "SOFTWARE", "OTHER"],
)
@pytest.mark.parametrize("priority", ["LOW", "MEDIUM", "HIGH"])
def test_accepts_allowed_values_and_trims_summary(category: str, priority: str) -> None:
    data = {**DATA, "category": category, "priority": priority}

    result = TicketClassification.model_validate(
        {**data, "summary": f" \n{data['summary']}\t "},
    )

    assert result.model_dump() == data


@pytest.mark.parametrize("field_name", ["category", "priority", "summary"])
def test_requires_every_field(field_name: str) -> None:
    data = {key: value for key, value in DATA.items() if key != field_name}

    with pytest.raises(ValidationError) as error:
        TicketClassification.model_validate(data)

    assert error.value.errors()[0]["loc"] == (field_name,)


@pytest.mark.parametrize(
    ("field_name", "invalid_value"),
    [
        ("category", "DATABASE"), ("category", "network"), ("category", " NETWORK "),
        ("category", b"NETWORK"), ("category", 123), ("category", None),
        ("priority", "URGENT"), ("priority", "low"), ("priority", " HIGH "),
        ("priority", b"LOW"), ("priority", True), ("priority", None),
        ("summary", ""), ("summary", " \t\n"), ("summary", "\u00a0"),
        ("summary", 123), ("summary", True), ("summary", None), ("summary", b"text"),
    ],
)
def test_rejects_invalid_fields(field_name: str, invalid_value: object) -> None:
    with pytest.raises(ValidationError) as error:
        TicketClassification.model_validate({**DATA, field_name: invalid_value})

    assert error.value.errors()[0]["loc"] == (field_name,)


def test_rejects_extra_fields() -> None:
    with pytest.raises(ValidationError) as error:
        TicketClassification.model_validate({**DATA, "confidence": 0.99})

    assert error.value.errors()[0]["type"] == "extra_forbidden"


def test_result_cannot_be_reassigned() -> None:
    result = TicketClassification.model_validate(DATA)

    with pytest.raises(ValidationError) as error:
        result.summary = "A different synthetic summary."

    assert error.value.errors()[0]["type"] == "frozen_instance"
    assert result.summary == DATA["summary"]


def test_object_displays_omit_summary() -> None:
    result = TicketClassification.model_validate(DATA)

    assert DATA["summary"] not in str(result)
    assert DATA["summary"] not in repr(result)


def test_schema_accepts_a_semantically_incorrect_classification() -> None:
    case = {
        "ticket": "The synthetic laptop keyboard has physically broken keys.",
        "expected_category": "HARDWARE",
        "model_output": {
            "category": "NETWORK",
            "priority": "LOW",
            "summary": "The synthetic keyboard has physically broken keys.",
        },
    }

    result = TicketClassification.model_validate(case["model_output"])

    assert result.category == "NETWORK"
    assert result.category != case["expected_category"], case["ticket"]
