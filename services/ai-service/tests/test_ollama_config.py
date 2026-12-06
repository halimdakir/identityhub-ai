import pytest
from pydantic import ValidationError

from identityhub_ai.providers.ollama_config import OllamaConfig


def test_configured_port_keeps_endpoint_on_loopback() -> None:
    config = OllamaConfig(port=12345, max_http_response_bytes=32_768)

    assert config.base_url == "http://127.0.0.1:12345"
    assert config.max_http_response_bytes == 32_768


def test_default_config_selects_the_pinned_local_model_and_generation_limit() -> None:
    config = OllamaConfig()

    assert config.model == "qwen2.5:1.5b-instruct-q4_K_M"
    assert config.base_url == "http://127.0.0.1:11434"
    assert config.max_output_tokens == 256


@pytest.mark.parametrize(
    "values",
    [
        {"base_url": "http://example.invalid:11434"},
        {"host": "example.invalid"},
        {"model": "qwen2.5"},
        {"model": "remote:cloud"},
        {"port": "11434"},
        {"port": 0},
        {"port": 65536},
        {"max_http_response_bytes": 0},
        {"max_http_response_bytes": True},
        {"max_output_tokens": 0},
        {"max_output_tokens": "256"},
    ],
)
def test_rejects_unpinned_models_and_invalid_settings(values: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        OllamaConfig.model_validate(values)
