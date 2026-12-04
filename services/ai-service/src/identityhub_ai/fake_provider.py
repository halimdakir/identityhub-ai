"""Deterministic model provider for synthetic offline tests."""

from identityhub_ai.model_request import ModelRequest


class FakeProvider:
    """Return configured text and retain only the most recent request."""

    def __init__(self, response: str) -> None:
        if not isinstance(response, str):
            raise TypeError("response must be a string")

        self._response = response
        self.call_count: int = 0
        self.last_request: ModelRequest | None = None

    async def generate(self, request: ModelRequest) -> str:
        """Record the call and return the fixture without parsing or trimming it."""
        self.call_count += 1
        self.last_request = request
        return self._response
