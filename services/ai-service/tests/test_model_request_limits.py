import pytest
from pydantic import ValidationError

from identityhub_ai.classification_limits import ClassificationLimits
from identityhub_ai.model_request import ModelRequest


REQUEST_DATA = {
    "instructions": "Classify the synthetic ticket.",
    "company_policy": "AtlasCo uses HIGH for company-wide outages.",
    "user_input": "The synthetic laptop cannot connect to Wi-Fi.",
}
DEFAULT_MAXIMUMS = (
    ("instructions", 4_000),
    ("company_policy", 8_000),
    ("user_input", 8_000),
)
REQUEST_FIELDS = tuple(field for field, _ in DEFAULT_MAXIMUMS)


@pytest.mark.parametrize("field_name, maximum", DEFAULT_MAXIMUMS)
def test_constructor_enforces_default_boundaries(field_name: str, maximum: int) -> None:
    data = {**REQUEST_DATA, field_name: "x" * maximum}
    assert getattr(ModelRequest(**data), field_name) == data[field_name]

    with pytest.raises(ValidationError) as error:
        ModelRequest(**{**data, field_name: data[field_name] + "x"})

    assert error.value.errors()[0]["loc"] == (field_name,)


@pytest.mark.parametrize("field_name", REQUEST_FIELDS)
@pytest.mark.parametrize("maximum", [5, 12_000])
def test_application_can_tighten_or_raise_each_limit(
    field_name: str, maximum: int,
) -> None:
    limits = ClassificationLimits.model_validate({f"max_{field_name}_chars": maximum})
    data = {**REQUEST_DATA, field_name: "x" * maximum}

    request = ModelRequest.model_validate(data, context=limits)
    assert request.model_dump() == data

    with pytest.raises(ValidationError) as error:
        ModelRequest.model_validate(
            {**data, field_name: data[field_name] + "x"}, context=limits,
        )

    assert error.value.errors()[0]["loc"] == (field_name,)


@pytest.mark.parametrize("field_name", REQUEST_FIELDS)
def test_surrounding_whitespace_counts_toward_limit(field_name: str) -> None:
    limits = ClassificationLimits.model_validate({f"max_{field_name}_chars": 5})
    data = {**REQUEST_DATA, field_name: "  x  "}
    assert ModelRequest.model_validate(data, context=limits).model_dump() == data

    with pytest.raises(ValidationError):
        ModelRequest.model_validate({**data, field_name: "  x   "}, context=limits)


@pytest.mark.parametrize("field_name", REQUEST_FIELDS)
def test_character_limit_counts_unicode_code_points(field_name: str) -> None:
    limits = ClassificationLimits.model_validate({f"max_{field_name}_chars": 5})
    data = {**REQUEST_DATA, field_name: "é" * 5}
    assert ModelRequest.model_validate(data, context=limits).model_dump() == data

    with pytest.raises(ValidationError):
        ModelRequest.model_validate({**data, field_name: "é" * 6}, context=limits)


@pytest.mark.parametrize("context", [{}, "unexpected", True])
def test_rejects_invalid_validation_context(context: object) -> None:
    with pytest.raises(ValidationError, match="context must be ClassificationLimits"):
        ModelRequest.model_validate(REQUEST_DATA, context=context)


@pytest.mark.parametrize("override_field", ["limits", "context"])
def test_request_payload_cannot_override_limits(override_field: str) -> None:
    data = {
        **REQUEST_DATA,
        "user_input": "x" * 8_001,
        override_field: {"max_user_input_chars": 12_000},
    }

    with pytest.raises(ValidationError) as error:
        ModelRequest.model_validate(data)

    locations = {item["loc"] for item in error.value.errors()}
    assert ("user_input",) in locations
    assert (override_field,) in locations


@pytest.mark.parametrize("field_name", REQUEST_FIELDS)
def test_existing_request_is_rechecked_against_current_limits(field_name: str) -> None:
    request = ModelRequest.model_validate({**REQUEST_DATA, field_name: "x" * 6})
    tighter_limits = ClassificationLimits.model_validate({f"max_{field_name}_chars": 5})

    with pytest.raises(ValidationError) as error:
        ModelRequest.model_validate(request, context=tighter_limits)

    assert error.value.errors()[0]["loc"] == (field_name,)


def test_supplied_limit_configuration_is_revalidated() -> None:
    invalid_limits = ClassificationLimits().model_copy(
        update={"max_user_input_chars": True},
    )

    with pytest.raises(ValidationError):
        ModelRequest.model_validate(
            {**REQUEST_DATA, "user_input": "x"}, context=invalid_limits,
        )


def test_size_error_text_omits_request_content() -> None:
    marker = "synthetic-private-payload"
    limits = ClassificationLimits(max_user_input_chars=5)

    with pytest.raises(ValidationError) as error:
        ModelRequest.model_validate({**REQUEST_DATA, "user_input": marker}, context=limits)

    assert "at most 5 characters" in str(error.value)
    assert marker not in str(error.value)
