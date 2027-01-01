"""Shared by the loaders of the packaged documents."""

from __future__ import annotations

from collections.abc import Callable
from functools import wraps


def damage_is_value_error[**P, R](parse: Callable[P, R]) -> Callable[P, R]:
    """Report a missing key or a value of the wrong type as the ValueError the loaders promise."""

    @wraps(parse)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        try:
            return parse(*args, **kwargs)
        except (AttributeError, LookupError, TypeError) as err:
            raise ValueError(f"malformed document: {type(err).__name__}: {err}") from err

    return wrapper
