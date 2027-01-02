"""Reads the lists that outside providers publish. Their text is untrusted."""

import re
from typing import Annotated, Any, TypeGuard

from pydantic import (
    BaseModel,
    Field,
    FiniteFloat,
    ValidationError,
    ValidatorFunctionWrapHandler,
    WrapValidator,
)

MODEL_NAME_MAX_LENGTH = 200
MODEL_LABEL_MAX_LENGTH = 100
_MODEL_NAME = re.compile(rf"[A-Za-z0-9][A-Za-z0-9._:/@+-]{{0,{MODEL_NAME_MAX_LENGTH - 1}}}")


def _or_none(value: Any, handler: ValidatorFunctionWrapHandler) -> Any:
    try:
        return handler(value)
    except ValidationError:
        return None


# A field in a form that is not known counts as missing, and does not lose the whole list.
type Lenient[T] = Annotated[T | None, WrapValidator(_or_none)]
type TokenCount = Lenient[Annotated[int, Field(gt=0)]]
type Price = Lenient[Annotated[FiniteFloat, Field(ge=0)]]


class RawList(BaseModel):
    """The form every list has; each entry is read apart, so a broken one hides only itself."""

    data: list[dict[str, Any]]


def is_model_name(value: Any) -> TypeGuard[str]:
    """Return whether the value can be a model's name, which requests and pages then use."""
    return isinstance(value, str) and _MODEL_NAME.fullmatch(value) is not None


def clean_label(value: Any, model: str) -> str:
    """Return the name to show for a model: the provider's, without invisible characters."""
    label = "".join(char for char in value if char.isprintable()) if isinstance(value, str) else ""
    return label.strip()[:MODEL_LABEL_MAX_LENGTH] or model[:MODEL_LABEL_MAX_LENGTH]
