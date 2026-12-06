"""Validated structure for a proposed ticket classification."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator

from identityhub_ai.classification_limits import ClassificationLimits


class TicketClassification(BaseModel):
    """Immutable response structure; validity does not establish correctness."""

    model_config = ConfigDict(
        strict=True,
        frozen=True,
        extra="forbid",
        hide_input_in_errors=True,
        revalidate_instances="always",
    )

    category: Literal[
        "NETWORK", "AUTHENTICATION", "HARDWARE", "SOFTWARE", "OTHER",
    ]
    priority: Literal["LOW", "MEDIUM", "HIGH"]
    summary: str = Field(min_length=1, repr=False)

    @field_validator("summary")
    @classmethod
    def validate_summary(cls, value: str, info: ValidationInfo) -> str:
        if info.context is None:
            limits = ClassificationLimits()
        elif isinstance(info.context, ClassificationLimits):
            limits = ClassificationLimits.model_validate(info.context)
        else:
            raise ValueError("validation context must be ClassificationLimits")

        summary = value.strip()
        if not summary:
            raise ValueError("must contain non-whitespace characters")
        if len(summary) > limits.max_summary_chars:
            raise ValueError(f"must contain at most {limits.max_summary_chars} characters")
        return summary
