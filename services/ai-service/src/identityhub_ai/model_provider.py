"""Awaitable provider boundary for ticket classification."""

from typing import Protocol

from identityhub_ai.model_request import ModelRequest


class ModelProvider(Protocol):
    """Structural contract; implementations do not need shared inheritance."""

    async def generate(self, request: ModelRequest) -> str:
        """Return untrusted text intended as JSON, without parsing it.

        Implementations report provider failures with ProviderError and propagate
        caller cancellation. Use a finally block or an async context manager
        to release resources when the calling task is cancelled.
        Response validation belongs to the caller.
        """
        ...
