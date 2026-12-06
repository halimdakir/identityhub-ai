"""Apply a cooperative deadline to a single provider call."""

import asyncio
from typing import Annotated

from pydantic import ConfigDict, Field, TypeAdapter

from identityhub_ai.errors import ProviderError, ProviderTimeoutError
from identityhub_ai.model_provider import ModelProvider
from identityhub_ai.model_request import ModelRequest


_TIMEOUT_SECONDS = TypeAdapter(
    Annotated[float, Field(strict=True, gt=0, allow_inf_nan=False)],
    config=ConfigDict(hide_input_in_errors=True),
)


def validate_provider_timeout(seconds: float) -> float:
    return _TIMEOUT_SECONDS.validate_python(seconds)


async def generate_with_deadline(provider: ModelProvider, request: ModelRequest, seconds: float) -> str:
    loop = asyncio.get_running_loop()
    expires_at = loop.time() + seconds
    deadline = asyncio.timeout_at(expires_at)
    try:
        async with deadline:
            response = await provider.generate(request)
    except TimeoutError:
        if deadline.expired() or loop.time() >= expires_at:
            raise ProviderTimeoutError() from None
        # A provider's own transport timer can fire before our deadline.
        raise ProviderError() from None

    # A reply can arrive before the cancellation callback gets a turn to run.
    if deadline.expired() or loop.time() >= expires_at:
        raise ProviderTimeoutError()
    return response
