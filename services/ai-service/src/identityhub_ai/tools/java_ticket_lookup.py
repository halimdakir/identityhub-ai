"""Read one synthetic ticket status from the local Java HTTP API."""

import asyncio
import json
from contextlib import aclosing

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from identityhub_ai.errors import InvalidLookupInputError, TicketLookupExecutionError, TicketLookupTimeoutError
from identityhub_ai.tools.ticket_lookup import TicketLookupArguments, TicketLookupResult


class JavaTicketLookupConfig(BaseModel):
    """Trusted settings for one loopback lookup."""

    model_config = ConfigDict(
        strict=True, frozen=True, extra="forbid", revalidate_instances="always", hide_input_in_errors=True,
    )

    port: int = Field(default=8080, ge=1, le=65535)
    timeout_seconds: float = Field(default=5.0, gt=0, allow_inf_nan=False)
    max_response_bytes: int = Field(default=1_024, gt=0)


class JavaTicketLookup:
    """Call the fixed Java route without sending caller scope or credentials."""

    def __init__(
        self, config: JavaTicketLookupConfig, *, transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._config = JavaTicketLookupConfig.model_validate(config)
        self._transport = transport

    async def lookup(self, arguments: TicketLookupArguments) -> TicketLookupResult | None:
        try:
            arguments = TicketLookupArguments.model_validate(arguments)
        except ValidationError:
            raise InvalidLookupInputError() from None

        request = httpx.Request(
            "GET",
            f"http://127.0.0.1:{self._config.port}/api/v1/tickets/{arguments.ticket_id}",
            headers={"Accept": "application/json", "Accept-Encoding": "identity"},
        )
        transport = self._transport
        if transport is None:
            transport = httpx.AsyncHTTPTransport(retries=0, trust_env=False)

        try:
            async with asyncio.timeout(self._config.timeout_seconds):
                async with transport:
                    # Send directly to the transport to avoid redirect handling and request logging.
                    response = await transport.handle_async_request(request)
                    async with aclosing(response):
                        fields = await self._read_json(response)
                if response.status_code == 404:
                    if fields == {"code": "TICKET_UNAVAILABLE"}:
                        return None
                    raise TicketLookupExecutionError()
                ticket = TicketLookupResult.model_validate(fields)
                if ticket.ticket_id != arguments.ticket_id:
                    raise TicketLookupExecutionError()
                return ticket
        except (TimeoutError, httpx.TimeoutException):
            raise TicketLookupTimeoutError() from None
        except (httpx.HTTPError, ValueError, RecursionError):
            raise TicketLookupExecutionError() from None

    async def _read_json(self, response: httpx.Response) -> object:
        media_type = response.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        if (
            response.status_code not in (200, 404)
            or media_type != "application/json"
            or response.headers.get("content-encoding", "identity").lower() != "identity"
        ):
            raise TicketLookupExecutionError()

        body = bytearray()
        async for chunk in response.aiter_bytes():
            if len(body) + len(chunk) > self._config.max_response_bytes:
                raise TicketLookupExecutionError()
            body.extend(chunk)
        return json.loads(body.decode("utf-8"), object_pairs_hook=_unique_fields)


def _unique_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    fields: dict[str, object] = {}
    for key, value in pairs:
        if key in fields:
            raise ValueError("Duplicate JSON field.")
        fields[key] = value
    return fields
