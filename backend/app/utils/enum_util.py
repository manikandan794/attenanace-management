from enum import Enum
from typing import Optional, Type, TypeVar

from fastapi import HTTPException, status

E = TypeVar("E", bound=Enum)


def parse_enum_filter(
    enum_cls: Type[E],
    value: Optional[str],
    *,
    allow_all: bool = False,
) -> Optional[E]:
    """
    Validate an optional enum query filter, returning HTTP 422 instead of
    allowing an unhandled ValueError (HTTP 500) on invalid client input.
    """
    if value is None or value == "":
        return None
    if allow_all and value == "ALL":
        return None
    try:
        return enum_cls(value)
    except ValueError:
        valid = ", ".join(member.value for member in enum_cls)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "INVALID_STATUS_FILTER",
                "message": f"Invalid status filter '{value}'. Expected one of: {valid}.",
            },
        )
