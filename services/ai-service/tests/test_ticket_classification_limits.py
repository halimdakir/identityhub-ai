import pytest
from pydantic import ValidationError

from identityhub_ai.classification.ticket_classification import TicketClassification
from identityhub_ai.classification_limits import ClassificationLimits


DATA = {"category": "NETWORK", "priority": "LOW", "summary": "Synthetic Wi-Fi issue."}


def test_constructor_enforces_default_summary_limit() -> None:
    maximum = ClassificationLimits().max_summary_chars
    data = {**DATA, "summary": "x" * maximum}
    assert TicketClassification(**data).summary == data["summary"]

    with pytest.raises(ValidationError):
        TicketClassification(**{**data, "summary": "x" * (maximum + 1)})


@pytest.mark.parametrize("maximum", [1, 5, 700])
def test_custom_limit_counts_trimmed_unicode_code_points(maximum: int) -> None:
    limits = ClassificationLimits(max_summary_chars=maximum)
    summary = "é" * maximum

    result = TicketClassification.model_validate(
        {**DATA, "summary": f" \t{summary}\n "}, context=limits,
    )
    assert result.summary == summary

    with pytest.raises(ValidationError):
        TicketClassification.model_validate(
            {**DATA, "summary": summary + "é"}, context=limits,
        )


@pytest.mark.parametrize("context", [{}, "unexpected", True])
def test_rejects_invalid_validation_context(context: object) -> None:
    with pytest.raises(ValidationError, match="context must be ClassificationLimits"):
        TicketClassification.model_validate(DATA, context=context)


@pytest.mark.parametrize("override_field", ["limits", "context"])
def test_response_payload_cannot_raise_summary_limit(override_field: str) -> None:
    data = {
        **DATA,
        "summary": "x" * 501,
        override_field: {"max_summary_chars": 1_000},
    }

    with pytest.raises(ValidationError) as error:
        TicketClassification.model_validate(data)

    locations = {item["loc"] for item in error.value.errors()}
    assert ("summary",) in locations
    assert (override_field,) in locations


def test_existing_result_is_rechecked_against_current_limits() -> None:
    result = TicketClassification.model_validate({**DATA, "summary": "x" * 6})

    with pytest.raises(ValidationError):
        TicketClassification.model_validate(
            result, context=ClassificationLimits(max_summary_chars=5),
        )


def test_supplied_limit_configuration_is_revalidated() -> None:
    invalid_limits = ClassificationLimits().model_copy(update={"max_summary_chars": True})

    with pytest.raises(ValidationError):
        TicketClassification.model_validate(DATA, context=invalid_limits)


def test_size_error_text_omits_summary_content() -> None:
    marker = "synthetic-private-summary"

    with pytest.raises(ValidationError) as error:
        TicketClassification.model_validate(
            {**DATA, "summary": marker}, context=ClassificationLimits(max_summary_chars=5),
        )

    assert "at most 5 characters" in str(error.value)
    assert marker not in str(error.value)
