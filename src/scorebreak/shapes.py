"""Take responses apart and put them back together, whatever type they are."""

from __future__ import annotations

import copy
import dataclasses
from collections.abc import Callable
from typing import Any

Fields = tuple[dict[Any, Any], Callable[[dict[Any, Any]], Any]]
Items = tuple[list[Any], Callable[[list[Any]], Any]]


def fields(value: Any) -> Fields | None:
    """The named parts of a dict, dataclass or pydantic model."""
    if isinstance(value, dict):
        return value, dict
    if hasattr(value, "model_copy") and hasattr(type(value), "model_fields"):
        names = type(value).model_fields
        return {n: getattr(value, n) for n in names}, lambda new: value.model_copy(update=new)
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        names = [f.name for f in dataclasses.fields(value)]

        def rebuild(new: dict[Any, Any]) -> Any:
            made = copy.copy(value)
            for name, part in new.items():
                object.__setattr__(made, name, part)  # also works when frozen
            return made

        return {n: getattr(value, n) for n in names}, rebuild
    return None


def items(value: Any) -> Items | None:
    """The parts of a list, tuple or one-dimensional array."""
    if type(value) in (list, tuple):
        return list(value), type(value)
    if getattr(value, "ndim", None) == 1 and type(value).__module__ == "numpy":
        import numpy

        return value.tolist(), lambda new: numpy.array(new)
    return None
