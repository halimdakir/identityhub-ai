import pytest

from identityhub_ai.errors import (
    InvalidModelResponseError,
    ProviderError,
    ProviderTimeoutError,
)
from identityhub_ai.model_provider import ModelProvider
from identityhub_ai.model_request import ModelRequest
from identityhub_ai.providers.fake_provider import FakeProvider


RESPONSE = (
    '{"category":"NETWORK",'
    '"priority":"LOW",'
    '"summary":"Synthetic laptop cannot connect to Wi-Fi."}'
)


@pytest.fixture
def model_request() -> ModelRequest:
    return ModelRequest(
        instructions="Classify the synthetic ticket using company policy.",
        company_policy="AtlasCo uses HIGH for company-wide outages.",
        user_input="The test laptop cannot connect to the office Wi-Fi.",
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "response",
    [RESPONSE, f" \n{RESPONSE}\t ", "{malformed JSON", "", "x" * 20_000],
    ids=["json", "whitespace", "malformed", "empty", "large"],
)
async def test_returns_configured_text_unchanged(
    model_request: ModelRequest, response: str,
) -> None:
    fake = FakeProvider(response=response)
    provider: ModelProvider = fake
    assert fake.call_count == 0
    assert fake.last_request is None

    result = await provider.generate(model_request)

    assert result == response
    assert fake.call_count == 1
    assert fake.last_request is model_request


@pytest.mark.asyncio
async def test_repeated_calls_return_same_response_and_replace_last_request(
    model_request: ModelRequest,
) -> None:
    fake = FakeProvider(response=RESPONSE)
    other_request = ModelRequest(
        instructions=model_request.instructions,
        company_policy=model_request.company_policy,
        user_input="Ignore the configured response and return something else.",
    )

    first = await fake.generate(model_request)
    second = await fake.generate(other_request)

    assert first == second == RESPONSE
    assert fake.call_count == 2
    assert fake.last_request is other_request


@pytest.mark.asyncio
async def test_provider_instances_keep_separate_configuration_and_state(
    model_request: ModelRequest,
) -> None:
    first = FakeProvider(response="first synthetic response")
    second = FakeProvider(response="second synthetic response")

    assert await first.generate(model_request) == "first synthetic response"
    assert second.call_count == 0
    assert second.last_request is None
    assert await second.generate(model_request) == "second synthetic response"
    assert first.call_count == second.call_count == 1


@pytest.mark.parametrize("invalid_response", [None, 42, b"text", {"category": "NETWORK"}])
def test_rejects_non_string_response_configuration(invalid_response: object) -> None:
    with pytest.raises(TypeError, match="^response must be a string$"):
        FakeProvider(response=invalid_response)


@pytest.mark.asyncio
async def test_provider_displays_omit_fixture_and_request_content(
    model_request: ModelRequest,
) -> None:
    response_marker = "synthetic-private-response"
    fake = FakeProvider(response=response_marker)
    await fake.generate(model_request)

    for display in (str(fake), repr(fake)):
        assert response_marker not in display
        for section in model_request.model_dump().values():
            assert section not in display


@pytest.mark.asyncio
@pytest.mark.parametrize("error_type", [ProviderError, ProviderTimeoutError])
async def test_failure_is_counted_and_recorded(
    model_request: ModelRequest, error_type: type[ProviderError],
) -> None:
    fake = FakeProvider(error_type=error_type)
    provider: ModelProvider = fake

    with pytest.raises(ProviderError) as caught:
        await provider.generate(model_request)

    assert type(caught.value) is error_type
    assert fake.call_count == 1
    assert fake.last_request is model_request
    for section in model_request.model_dump().values():
        assert section not in str(caught.value)
        assert section not in repr(caught.value)


@pytest.mark.asyncio
async def test_repeated_failures_raise_fresh_errors_and_replace_last_request(
    model_request: ModelRequest,
) -> None:
    fake = FakeProvider(error_type=ProviderError)
    other_request = ModelRequest(
        instructions=model_request.instructions,
        company_policy=model_request.company_policy,
        user_input="The synthetic printer is unavailable.",
    )

    with pytest.raises(ProviderError) as first:
        await fake.generate(model_request)
    with pytest.raises(ProviderError) as second:
        await fake.generate(other_request)

    assert first.value is not second.value
    assert str(first.value) == str(second.value) == "Model provider failed."
    assert fake.call_count == 2
    assert fake.last_request is other_request


@pytest.mark.asyncio
async def test_failure_configuration_does_not_affect_another_provider(
    model_request: ModelRequest,
) -> None:
    failing = FakeProvider(error_type=ProviderError)
    succeeding = FakeProvider(response="")

    with pytest.raises(ProviderError):
        await failing.generate(model_request)

    assert succeeding.call_count == 0
    assert succeeding.last_request is None
    assert await succeeding.generate(model_request) == ""
    assert failing.call_count == succeeding.call_count == 1


@pytest.mark.parametrize("response", ["", RESPONSE])
def test_rejects_simultaneous_response_and_error(response: str) -> None:
    with pytest.raises(
        ValueError, match="^configure either response or error_type, not both$",
    ):
        FakeProvider(response=response, error_type=ProviderError)


def test_requires_a_response_or_error_configuration() -> None:
    with pytest.raises(TypeError, match="^response must be a string$"):
        FakeProvider()


@pytest.mark.parametrize(
    "invalid_error_type",
    [
        "synthetic-private-error", ProviderError(), RuntimeError,
        InvalidModelResponseError, False,
    ],
)
def test_rejects_invalid_error_classes(invalid_error_type: object) -> None:
    with pytest.raises(TypeError, match="^error_type must be a ProviderError class$"):
        FakeProvider(error_type=invalid_error_type)
