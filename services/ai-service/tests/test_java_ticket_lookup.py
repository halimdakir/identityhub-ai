import asyncio
import logging
from collections.abc import AsyncIterator
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from identityhub_ai.errors import InvalidLookupInputError, TicketLookupExecutionError, TicketLookupTimeoutError
from identityhub_ai.tools.ticket_lookup import TicketLookupArguments, TicketLookupResult

httpx = pytest.importorskip("httpx", reason="Java ticket lookup tests require the optional HTTPX lock")

from identityhub_ai.tools.java_ticket_lookup import JavaTicketLookup, JavaTicketLookupConfig


_ARGUMENTS = TicketLookupArguments(ticket_id="T-1042")
_RESULT = {"ticket_id": "T-1042", "status": "OPEN"}
_JSON = {"Content-Type": "application/json"}
_DETAIL = "synthetic-java-error-detail"


@pytest.mark.asyncio
async def test_returns_matching_ticket_and_sends_only_the_id(monkeypatch: pytest.MonkeyPatch) -> None:
    handler = Mock(return_value=httpx.Response(200, json=_RESULT))
    mocked_transport = httpx.MockTransport(handler)
    transport_factory = Mock(return_value=mocked_transport)
    monkeypatch.setattr(httpx, "AsyncHTTPTransport", transport_factory)

    lookup = JavaTicketLookup(JavaTicketLookupConfig(port=12345))
    assert await lookup.lookup(_ARGUMENTS) == TicketLookupResult(**_RESULT)

    transport_factory.assert_called_once_with(retries=0, trust_env=False)
    handler.assert_called_once()
    request = handler.call_args.args[0]
    assert request.method == "GET"
    assert str(request.url) == "http://127.0.0.1:12345/api/v1/tickets/T-1042"
    assert dict(request.headers) == {
        "host": "127.0.0.1:12345", "accept": "application/json", "accept-encoding": "identity",
    }
    assert request.content == b""


@pytest.mark.asyncio
async def test_maps_documented_unavailability_to_none() -> None:
    handler = Mock(return_value=httpx.Response(404, json={"code": "TICKET_UNAVAILABLE"}))
    lookup = JavaTicketLookup(JavaTicketLookupConfig(), transport=httpx.MockTransport(handler))

    assert await lookup.lookup(_ARGUMENTS) is None
    handler.assert_called_once()


@pytest.mark.asyncio
async def test_invalid_input_never_reaches_transport() -> None:
    handler = Mock()
    lookup = JavaTicketLookup(JavaTicketLookupConfig(), transport=httpx.MockTransport(handler))

    with pytest.raises(InvalidLookupInputError):
        await lookup.lookup(TicketLookupArguments.model_construct(ticket_id="bad-id"))

    handler.assert_not_called()


@pytest.mark.parametrize("reply", [
    pytest.param(httpx.ConnectError(_DETAIL), id="connection-error"),
    pytest.param(httpx.Response(503, text=_DETAIL), id="upstream-failure"),
    pytest.param(httpx.Response(302, headers={"Location": "http://127.0.0.1:12346/unexpected"}), id="redirect"),
    pytest.param(httpx.Response(404, json={"code": "ROUTE_NOT_FOUND"}), id="unrelated-404"),
    pytest.param(httpx.Response(404, text='{"code":"TICKET_UNAVAILABLE"}'), id="non-json-404"),
    pytest.param(httpx.Response(404, json={"code": "TICKET_UNAVAILABLE", "detail": _DETAIL}), id="extra-field-404"),
    pytest.param(httpx.Response(404, headers=_JSON, content=b'{"code":"OTHER","code":"TICKET_UNAVAILABLE"}'),
                 id="ambiguous-404"),
    pytest.param(httpx.Response(200, headers=_JSON, content=b'{"ticket_id":'), id="malformed-json"),
    pytest.param(httpx.Response(200, headers=_JSON, content=b"\xff"), id="malformed-utf8"),
    pytest.param(httpx.Response(200, json=_RESULT, headers={"Content-Encoding": "unsupported"}), id="encoded-body"),
    pytest.param(httpx.Response(200, json={**_RESULT, "ticket_id": "T-1043"}), id="wrong-ticket"),
    pytest.param(httpx.Response(200, json={**_RESULT, "status": "UNKNOWN"}), id="wrong-status"),
])
@pytest.mark.asyncio
async def test_invalid_replies_fail_after_one_request(
    reply: httpx.Response | httpx.HTTPError, caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO)
    handler = Mock(side_effect=[reply])
    lookup = JavaTicketLookup(JavaTicketLookupConfig(), transport=httpx.MockTransport(handler))

    with pytest.raises(TicketLookupExecutionError, match=r"^Ticket lookup failed\.$"):
        await lookup.lookup(_ARGUMENTS)

    handler.assert_called_once()
    assert _DETAIL not in caplog.text


@pytest.mark.parametrize("extra_byte", [False, True], ids=["exact-limit", "one-byte-over"])
@pytest.mark.asyncio
async def test_bounds_streamed_response_bytes(extra_byte: bool) -> None:
    payload = b'{"ticket_id":"T-1042","status":"OPEN"}'

    async def chunks() -> AsyncIterator[bytes]:
        yield payload[:20]
        yield payload[20:]
        if extra_byte:
            yield b" "
            pytest.fail("The adapter read past the oversized chunk")

    response = httpx.Response(200, headers=_JSON, content=chunks())
    config = JavaTicketLookupConfig(max_response_bytes=len(payload))
    lookup = JavaTicketLookup(config, transport=httpx.MockTransport(lambda _: response))

    if extra_byte:
        with pytest.raises(TicketLookupExecutionError):
            await lookup.lookup(_ARGUMENTS)
    else:
        assert await lookup.lookup(_ARGUMENTS) == TicketLookupResult(**_RESULT)
    assert response.is_closed


@pytest.mark.parametrize("caller_cancels", [False, True], ids=["deadline", "caller-cancellation"])
@pytest.mark.asyncio
async def test_interrupted_read_closes_response(caller_cancels: bool) -> None:
    reading = asyncio.Event()

    async def stalled_body() -> AsyncIterator[bytes]:
        reading.set()
        await asyncio.Event().wait()
        yield b"{}"

    response = httpx.Response(200, headers=_JSON, content=stalled_body())
    handler = Mock(return_value=response)
    config = JavaTicketLookupConfig(timeout_seconds=60 if caller_cancels else 0.05)
    lookup = JavaTicketLookup(config, transport=httpx.MockTransport(handler))

    async with asyncio.timeout(2):
        async with asyncio.TaskGroup() as group:
            task = group.create_task(_capture_timeout(lookup))
            await reading.wait()
            if caller_cancels:
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
            else:
                assert await task == "Ticket lookup timed out."

    handler.assert_called_once()
    assert response.is_closed


async def _capture_timeout(lookup: JavaTicketLookup) -> str | None:
    try:
        await lookup.lookup(_ARGUMENTS)
    except TicketLookupTimeoutError as exc:
        return str(exc)
    return None


@pytest.mark.parametrize("settings", [{"port": "8080"}, {"port": 0}, {"timeout_seconds": float("inf")},
                                     {"max_response_bytes": 0}, {"base_url": "http://localhost"}])
def test_rejects_invalid_transport_settings(settings: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        JavaTicketLookupConfig.model_validate(settings)
