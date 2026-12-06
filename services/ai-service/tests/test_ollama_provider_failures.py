import asyncio
import json
import logging
from collections.abc import AsyncIterator
from unittest.mock import Mock

import pytest

from identityhub_ai.classification.ticket_classifier import TicketClassifier
from identityhub_ai.errors import InvalidModelResponseError, ProviderError, ProviderTimeoutError
from identityhub_ai.providers.ollama_config import OllamaConfig

httpx = pytest.importorskip("httpx", reason="Ollama transport tests require the optional HTTPX lock")

from identityhub_ai.providers.ollama_provider import OllamaProvider


_TICKET = "synthetic-ticket-marker"
_POLICY = "synthetic-policy-marker"
_DETAIL = "synthetic-upstream-marker"
_CONTENT = '{"category":"HARDWARE","priority":"LOW","summary":"Broken key."}'
_ENVELOPE = json.dumps({"message": {"content": _CONTENT}}).encode()


@pytest.mark.asyncio
@pytest.mark.parametrize(("reply", "error"), [
    pytest.param(httpx.ConnectError(_DETAIL), ProviderError, id="connection-refused"),
    pytest.param(httpx.Response(503, text=_DETAIL, extensions={"reason_phrase": _DETAIL.encode()}),
                 ProviderError, id="http-error"),
    pytest.param(httpx.Response(307, headers={"Location": f"/{_DETAIL}"}),
                 ProviderError, id="redirect"),
    pytest.param(httpx.Response(200, text=_DETAIL), ProviderError, id="malformed-envelope"),
    pytest.param(httpx.Response(200, json={"message": {"content": 7}}),
                 ProviderError, id="invalid-envelope"),
    pytest.param(httpx.Response(200, content=_ENVELOPE, headers={"Content-Encoding": "unsupported"}),
                 ProviderError, id="encoded-envelope"),
    pytest.param(httpx.Response(200, json={"message": {"content": _DETAIL}}),
                 InvalidModelResponseError, id="invalid-model-reply"),
])
async def test_failure_after_one_request_has_safe_diagnostics(
    reply: httpx.Response | httpx.HTTPError, error: type[Exception], caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO)
    handler = Mock(side_effect=[reply])
    provider = OllamaProvider(OllamaConfig(), transport=httpx.MockTransport(handler))

    with pytest.raises(error) as caught:
        await TicketClassifier(provider, _POLICY).classify(_TICKET)

    handler.assert_called_once()
    assert str(caught.value) == str(error())
    for marker in (_TICKET, _POLICY, _DETAIL):
        assert marker not in caplog.text


@pytest.mark.asyncio
@pytest.mark.parametrize("extra_byte", [False, True], ids=["exact-limit", "one-byte-over"])
async def test_envelope_byte_limit_across_chunks(extra_byte: bool) -> None:
    async def chunks() -> AsyncIterator[bytes]:
        yield _ENVELOPE
        if extra_byte:
            yield b" "  # Trailing whitespace keeps the JSON valid.
            pytest.fail("The adapter read past the oversized chunk")

    response = httpx.Response(200, content=chunks())
    config = OllamaConfig(max_http_response_bytes=len(_ENVELOPE))
    provider = OllamaProvider(config, transport=httpx.MockTransport(lambda _: response))
    classifier = TicketClassifier(provider, _POLICY)

    if extra_byte:
        with pytest.raises(ProviderError, match=r"^Model provider failed\.$"):
            await classifier.classify(_TICKET)
    else:
        assert (await classifier.classify(_TICKET)).summary == "Broken key."
    assert response.is_closed


@pytest.mark.asyncio
@pytest.mark.parametrize("caller_cancels", [False, True], ids=["deadline", "caller-cancellation"])
async def test_interrupted_response_read_closes_stream(caller_cancels: bool) -> None:
    reading = asyncio.Event()

    async def stalled_body() -> AsyncIterator[bytes]:
        yield b"{"
        reading.set()
        await asyncio.Event().wait()

    response = httpx.Response(200, content=stalled_body())
    handler = Mock(return_value=response)
    provider = OllamaProvider(OllamaConfig(), transport=httpx.MockTransport(handler))
    classifier = TicketClassifier(provider, _POLICY, provider_timeout_seconds=60 if caller_cancels else 0.05)

    async with asyncio.timeout(2):
        task = asyncio.create_task(classifier.classify(_TICKET))
        try:
            await reading.wait()
            if caller_cancels:
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
            else:
                with pytest.raises(ProviderTimeoutError, match=r"^Model provider timed out\.$"):
                    await task
        finally:
            if not task.done():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    handler.assert_called_once()
    assert response.is_closed
