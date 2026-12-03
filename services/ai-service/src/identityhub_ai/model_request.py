"""Separate application instructions, company policy and user-supplied text."""

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator

from identityhub_ai.classification_limits import ClassificationLimits


class ModelRequest(BaseModel):
    """Immutable request sections; field separation does not grant authority."""

    model_config = ConfigDict(
        strict=True,
        frozen=True,
        extra="forbid",
        hide_input_in_errors=True,
        revalidate_instances="always",
    )

    instructions: str = Field(repr=False)
    company_policy: str = Field(repr=False)
    user_input: str = Field(repr=False)

    @field_validator("instructions", "company_policy", "user_input")
    @classmethod
    def validate_section(cls, value: str, info: ValidationInfo) -> str:
        if info.context is None:
            limits = ClassificationLimits()
        elif isinstance(info.context, ClassificationLimits):
            limits = ClassificationLimits.model_validate(info.context)
        else:
            raise ValueError("validation context must be ClassificationLimits")

        max_chars: int = getattr(limits, f"max_{info.field_name}_chars")
        if len(value) > max_chars:
            raise ValueError(f"must contain at most {max_chars} characters")
        if not value.strip():
            raise ValueError("must contain non-whitespace characters")
        return value
