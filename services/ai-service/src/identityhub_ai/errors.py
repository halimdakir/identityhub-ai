"""Expected application failures with fixed, payload-free messages."""

from typing import ClassVar


class ClassificationError(Exception):
    """Base for expected failures; constructors accept no external content."""

    _message: ClassVar[str] = "Ticket classification failed."

    def __init__(self) -> None:
        super().__init__(self._message)


class InvalidInputError(ClassificationError):
    """The classification input failed validation."""

    _message = "Ticket classification input is invalid."


class ProviderError(ClassificationError):
    """The model provider could not produce a response."""

    _message = "Model provider failed."


class ProviderTimeoutError(ProviderError):
    """The provider deadline expired; deadline enforcement is caller-owned."""

    _message = "Model provider timed out."


class InvalidModelResponseError(ClassificationError):
    """The provider response failed size, JSON or schema validation."""

    _message = "Model response is invalid."


class InvalidLookupInputError(Exception):
    """The question failed ticket lookup request validation."""

    def __init__(self) -> None:
        super().__init__("Ticket lookup input is invalid.")


class TicketLookupExecutionError(Exception):
    """The lookup handler failed while reading fixture data."""

    def __init__(self) -> None:
        super().__init__("Ticket lookup failed.")
