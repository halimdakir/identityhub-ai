"""Application-owned transport settings for local Ollama inference."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class OllamaConfig(BaseModel):
    """Select the pinned local model and bound generation and the HTTP response."""

    model_config = ConfigDict(
        strict=True,
        frozen=True,
        extra="forbid",
        validate_default=True,
        hide_input_in_errors=True,
        revalidate_instances="always",
    )

    port: int = Field(default=11434, ge=1, le=65535)
    model: Literal["qwen2.5:1.5b-instruct-q4_K_M"] = "qwen2.5:1.5b-instruct-q4_K_M"
    max_output_tokens: int = Field(default=256, gt=0)
    max_http_response_bytes: int = Field(default=65_536, gt=0)

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}"
