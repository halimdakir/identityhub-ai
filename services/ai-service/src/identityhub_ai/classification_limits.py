"""Configurable size limits for ticket classification."""

from pydantic import BaseModel, ConfigDict, Field


class ClassificationLimits(BaseModel):
    """Application-owned limits; response size is measured in UTF-8 bytes."""

    model_config = ConfigDict(
        strict=True,
        frozen=True,
        extra="forbid",
        validate_default=True,
        revalidate_instances="always",
    )

    max_instructions_chars: int = Field(default=4_000, gt=0)
    max_company_policy_chars: int = Field(default=8_000, gt=0)
    max_user_input_chars: int = Field(default=8_000, gt=0)
    max_response_bytes: int = Field(default=16_384, gt=0)
    max_summary_chars: int = Field(default=500, gt=0)
