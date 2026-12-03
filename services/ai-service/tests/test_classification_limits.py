import pytest
from pydantic import ValidationError

from identityhub_ai.classification_limits import ClassificationLimits


LIMIT_FIELDS = (
    "max_instructions_chars",
    "max_company_policy_chars",
    "max_user_input_chars",
    "max_response_bytes",
    "max_summary_chars",
)


def test_defaults_match_approved_size_limits() -> None:
    assert ClassificationLimits().model_dump() == {
        "max_instructions_chars": 4_000,
        "max_company_policy_chars": 8_000,
        "max_user_input_chars": 8_000,
        "max_response_bytes": 16_384,
        "max_summary_chars": 500,
    }


def test_application_can_override_limits_independently() -> None:
    limits = ClassificationLimits(
        max_user_input_chars=12_000,
        max_response_bytes=32_768,
    )

    assert limits.max_user_input_chars == 12_000
    assert limits.max_response_bytes == 32_768
    assert limits.max_company_policy_chars == 8_000


@pytest.mark.parametrize("field_name", LIMIT_FIELDS)
def test_accepts_smallest_positive_limit(field_name: str) -> None:
    limits = ClassificationLimits.model_validate({field_name: 1})

    assert getattr(limits, field_name) == 1


@pytest.mark.parametrize("field_name", LIMIT_FIELDS)
@pytest.mark.parametrize("invalid_value", [0, -1, "100", 1.0, True, None])
def test_rejects_invalid_limits(field_name: str, invalid_value: object) -> None:
    with pytest.raises(ValidationError) as error:
        ClassificationLimits.model_validate({field_name: invalid_value})

    assert error.value.errors()[0]["loc"] == (field_name,)


def test_rejects_misspelled_configuration_field() -> None:
    with pytest.raises(ValidationError) as error:
        ClassificationLimits.model_validate({"max_user_input_char": 8_000})

    assert error.value.errors()[0]["type"] == "extra_forbidden"


def test_limits_cannot_be_reassigned_after_validation() -> None:
    limits = ClassificationLimits()

    with pytest.raises(ValidationError) as error:
        limits.max_user_input_chars = 1

    assert error.value.errors()[0]["type"] == "frozen_instance"
    assert limits.max_user_input_chars == 8_000
