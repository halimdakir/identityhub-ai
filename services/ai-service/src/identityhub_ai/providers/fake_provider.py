"""Deterministic model provider for synthetic offline tests."""

from identityhub_ai.errors import ProviderError
from identityhub_ai.model_request import ModelRequest


class FakeProvider:
    """Return configured text or raise a configured provider error."""

    def __init__(
        self,
        response: str | None = None,
        *,
        error_type: type[ProviderError] | None = None,
    ) -> None:
        if error_type is None:
            if not isinstance(response, str):
                raise TypeError("response must be a string")
        else:
            if not isinstance(error_type, type) or not issubclass(
                error_type, ProviderError,
            ):
                raise TypeError("error_type must be a ProviderError class")
            if response is not None:
                raise ValueError("configure either response or error_type, not both")

        self._response = response
        self._error_type = error_type
        self.call_count: int = 0
        self.last_request: ModelRequest | None = None

    async def generate(self, request: ModelRequest) -> str:
        """Record each attempt, then raise a fresh error or return unchanged text."""
        self.call_count += 1
        self.last_request = request
        if self._error_type is not None:
            raise self._error_type()

        # Constructor validation guarantees a response in success mode.
        assert self._response is not None
        return self._response
