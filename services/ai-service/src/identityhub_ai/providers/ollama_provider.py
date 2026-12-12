"""Async adapter for the local Ollama chat API."""

from collections.abc import Mapping
from contextlib import aclosing
from copy import deepcopy

import httpx
from pydantic import BaseModel, ConfigDict, ValidationError

from identityhub_ai.classification.ticket_classification import TicketClassification
from identityhub_ai.errors import ProviderError
from identityhub_ai.model_request import ModelRequest
from identityhub_ai.providers.ollama_config import OllamaConfig


class _ChatMessage(BaseModel):
    model_config = ConfigDict(strict=True, hide_input_in_errors=True)

    content: str


class _ChatReply(BaseModel):
    model_config = ConfigDict(strict=True, hide_input_in_errors=True)

    message: _ChatMessage


class OllamaProvider:
    """Request one structured reply and leave response validation to the caller."""

    def __init__(
        self, config: OllamaConfig, *,
        response_schema: Mapping[str, object] | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._config = OllamaConfig.model_validate(config)
        self._response_schema = (
            TicketClassification.model_json_schema()
            if response_schema is None
            else deepcopy(dict(response_schema))
        )
        self._transport = transport

    async def generate(self, request: ModelRequest) -> str:
        payload = {
            "model": self._config.model,
            "messages": [
                {
                    "role": "system",
                    "content": f"{request.instructions}\n\nCompany policy:\n{request.company_policy}",
                },
                {"role": "user", "content": request.user_input},
            ],
            "stream": False,
            "format": self._response_schema,
            "options": {"num_predict": self._config.max_output_tokens},
        }

        chat_request = httpx.Request(
            "POST", f"{self._config.base_url}/api/chat",
            json=payload, headers={"Accept-Encoding": "identity"},
        )
        # Send one request directly. AsyncClient logs the server's reason phrase at INFO.
        transport = self._transport
        if transport is None:
            transport = httpx.AsyncHTTPTransport(trust_env=False)
        try:
            async with transport:
                response = await transport.handle_async_request(chat_request)
                async with aclosing(response):
                    if not response.is_success:
                        raise ProviderError()
                    if response.headers.get("content-encoding", "identity").lower() != "identity":
                        raise ProviderError()
                    body = bytearray()
                    async for chunk in response.aiter_bytes():
                        if len(body) + len(chunk) > self._config.max_http_response_bytes:
                            raise ProviderError()
                        body.extend(chunk)
            return _ChatReply.model_validate_json(body).message.content
        except (httpx.HTTPError, ValidationError):
            raise ProviderError() from None
