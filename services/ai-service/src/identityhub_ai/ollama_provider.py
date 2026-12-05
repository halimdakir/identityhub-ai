"""Async adapter for the local Ollama chat API."""

import httpx
from pydantic import BaseModel, ConfigDict, ValidationError

from identityhub_ai.errors import ProviderError
from identityhub_ai.model_request import ModelRequest
from identityhub_ai.ollama_config import OllamaConfig
from identityhub_ai.ticket_classification import TicketClassification


class _ChatMessage(BaseModel):
    model_config = ConfigDict(strict=True, hide_input_in_errors=True)

    content: str


class _ChatReply(BaseModel):
    model_config = ConfigDict(strict=True, hide_input_in_errors=True)

    message: _ChatMessage


class OllamaProvider:
    """Request a structured reply and leave classification validation to the caller."""

    def __init__(
        self, config: OllamaConfig, *, transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._config = OllamaConfig.model_validate(config)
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
            "format": TicketClassification.model_json_schema(),
            "options": {"num_predict": self._config.max_output_tokens},
        }

        try:
            async with httpx.AsyncClient(
                base_url=self._config.base_url,
                transport=self._transport,
                trust_env=False,
                follow_redirects=False,
                timeout=None,  # TicketClassifier owns the provider deadline.
                headers={"Accept-Encoding": "identity"},
            ) as client:
                body = bytearray()
                async with client.stream("POST", "/api/chat", json=payload) as response:
                    response.raise_for_status()
                    if response.headers.get("content-encoding", "identity").lower() != "identity":
                        raise ProviderError()
                    async for chunk in response.aiter_bytes():
                        if len(body) + len(chunk) > self._config.max_http_response_bytes:
                            raise ProviderError()
                        body.extend(chunk)
            return _ChatReply.model_validate_json(body).message.content
        except (httpx.HTTPError, ValidationError):
            raise ProviderError() from None
