from inspect import iscoroutinefunction

import pytest

from identityhub_ai.errors import ProviderError
from identityhub_ai.model_provider import ModelProvider
from identityhub_ai.model_request import ModelRequest


@pytest.fixture
def model_request() -> ModelRequest:
    return ModelRequest(
        instructions="Classify the synthetic ticket using company policy.",
        company_policy="AtlasCo uses HIGH for company-wide outages.",
        user_input="The test laptop cannot connect to the office Wi-Fi.",
    )


def test_generate_contract_is_asynchronous() -> None:
    assert iscoroutinefunction(ModelProvider.generate)


@pytest.mark.asyncio
async def test_awaits_provider_without_shared_inheritance(
    model_request: ModelRequest,
) -> None:
    class LocalProvider:
        async def generate(self, request: ModelRequest) -> str:
            assert request is model_request
            return "{synthetic malformed JSON"

    provider: ModelProvider = LocalProvider()

    response = await provider.generate(model_request)

    assert response == "{synthetic malformed JSON"


@pytest.mark.asyncio
async def test_provider_failure_propagates_through_await(
    model_request: ModelRequest,
) -> None:
    failure = ProviderError()

    class FailingProvider:
        async def generate(self, request: ModelRequest) -> str:
            raise failure

    provider: ModelProvider = FailingProvider()

    with pytest.raises(ProviderError) as caught:
        await provider.generate(model_request)

    assert caught.value is failure
