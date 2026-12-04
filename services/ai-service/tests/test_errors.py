import pytest

from identityhub_ai.errors import (
    ClassificationError,
    InvalidInputError,
    InvalidModelResponseError,
    ProviderError,
    ProviderTimeoutError,
)


@pytest.mark.parametrize(
    ("error_type", "expected_message"),
    [
        (InvalidInputError, "Ticket classification input is invalid."),
        (ProviderError, "Model provider failed."),
        (ProviderTimeoutError, "Model provider timed out."),
        (InvalidModelResponseError, "Model response is invalid."),
    ],
)
def test_expected_failures_have_fixed_messages_and_a_common_base(
    error_type: type[ClassificationError], expected_message: str,
) -> None:
    with pytest.raises(ClassificationError) as caught:
        raise error_type()

    assert type(caught.value) is error_type
    assert str(caught.value) == expected_message


@pytest.mark.parametrize(
    "error_type",
    [InvalidInputError, ProviderError, ProviderTimeoutError, InvalidModelResponseError],
)
def test_error_constructor_rejects_external_content(
    error_type: type[ClassificationError],
) -> None:
    with pytest.raises(TypeError):
        error_type("synthetic-private-payload")
