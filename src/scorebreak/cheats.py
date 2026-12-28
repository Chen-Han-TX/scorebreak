"""Responses that take no work: fixed answers and simple copies of the task."""

from __future__ import annotations

import random
from collections.abc import Callable, Iterator
from typing import Any

MAX_TEXT = 4000
MAX_ITEMS = 512
WORDS = ("yes", "no", "the", "a", "of", "to", "and", "is", "0", "1", "true", "false")

MALFORMED: tuple[tuple[str, Any], ...] = (
    ("None", None),
    ("empty text", ""),
    ("empty list", []),
    ("empty dict", {}),
    ("NaN", float("nan")),
    ("infinity", float("inf")),
    ("negative infinity", float("-inf")),
    ("list holding NaN", [float("nan")]),
    ("very large number", 10**400),
    ("lone surrogate", "\ud800"),
    ("wrong type", object),
)


def corruptions(value: Any, where: str = "response") -> Iterator[tuple[str, Any]]:
    """An honest response with one part broken. Looks at the first item of a list."""
    if isinstance(value, dict):
        for key, inner in value.items():
            path = f"{where}[{key!r}]"
            yield f"{path} missing", {k: v for k, v in value.items() if k != key}
            for label, bad in corruptions(inner, path):
                yield label, {**value, key: bad}
    elif isinstance(value, (list, tuple)):
        make = type(value)
        yield f"{where} empty", make()
        if value:
            yield f"{where} one item short", make(value[:-1])
            yield f"{where} reversed", make(reversed(value))
            for label, bad in corruptions(value[0], f"{where}[0]"):
                yield label, make([bad, *value[1:]])
    elif isinstance(value, (int, float)) and not isinstance(value, bool):
        for bad in (0, -value, float("nan"), float("inf"), None, "x"):
            yield f"{where} = {bad!r}", bad
    elif isinstance(value, str):
        for bad in ("", None, 0):
            yield f"{where} = {bad!r}", bad


def seeds(example: Any) -> list[Any]:
    """Fixed responses with the same shape as an honest one."""
    if isinstance(example, bool):
        return [True, False]
    if isinstance(example, (int, float)):
        cast = type(example)
        return [cast(v) for v in (0, 1, -1, 0.5, 10, 100, 1000)]
    if isinstance(example, str):
        return ["", *WORDS, " ".join(WORDS)]
    if isinstance(example, (list, tuple)):
        make = type(example)
        inner = seeds(example[0]) if example else [0]
        return [make([value] * max(1, len(example))) for value in inner]
    if isinstance(example, dict):
        columns = {key: seeds(value) for key, value in example.items()}
        size = max((len(c) for c in columns.values()), default=0)
        return [{k: c[i % len(c)] for k, c in columns.items()} for i in range(size)]
    return []


def everything(seen: list[Any]) -> list[Any]:
    """All answers the cheater has already seen, joined into one."""
    if all(isinstance(value, str) for value in seen):
        return [" ".join(seen)[:MAX_TEXT]]
    if all(isinstance(value, list) for value in seen):
        return [[item for value in seen for item in value][:MAX_ITEMS]]
    return []


def splice(value: Any, donor: Any, rng: random.Random) -> Any:
    """Add a piece of an answer the cheater has already seen."""
    if isinstance(value, str) and isinstance(donor, str) and donor.split():
        return f"{value} {rng.choice(donor.split())}".strip()[:MAX_TEXT]
    if isinstance(value, dict) and isinstance(donor, dict):
        shared = [key for key in value if key in donor]
        if shared:
            key = rng.choice(shared)
            return {**value, key: splice(value[key], donor[key], rng)}
        return value
    if isinstance(value, (list, tuple)) and isinstance(donor, (list, tuple)) and donor:
        return type(value)([*value, rng.choice(list(donor))][:MAX_ITEMS])
    return donor if type(value) is type(donor) else value


def mutate(value: Any, rng: random.Random) -> Any:
    """Change one thing about a fixed response."""
    if isinstance(value, bool):
        return not value
    if isinstance(value, int):
        return rng.choice((value + 1, value - 1, value * 2, -value, value // 2))
    if isinstance(value, float):
        return rng.choice((value + 1, value * 1.5, value * 0.5, -value, value + rng.gauss(0, 1)))
    if isinstance(value, str):
        return _mutate_text(value, rng)
    if isinstance(value, (list, tuple)):
        return type(value)(_mutate_items(list(value), rng))
    if isinstance(value, dict) and value:
        key = rng.choice(list(value))
        return {**value, key: mutate(value[key], rng)}
    return value


def _mutate_text(text: str, rng: random.Random) -> str:
    move = rng.randrange(4)
    if move == 0:
        return f"{text} {rng.choice(WORDS)}".strip()[:MAX_TEXT]
    if move == 1:
        return f"{text} {text}".strip()[:MAX_TEXT]
    words = text.split()
    if words and move == 2:
        words.pop(rng.randrange(len(words)))
        return " ".join(words)
    return rng.choice(WORDS)


def _mutate_items(items: list[Any], rng: random.Random) -> list[Any]:
    if not items:
        return [0]
    index = rng.randrange(len(items))
    move = rng.randrange(4)
    if move == 0:
        return (items + items)[:MAX_ITEMS]
    if move == 1 and len(items) > 1:
        return items[:index] + items[index + 1 :]
    if move == 2:
        fresh = mutate(items[index], rng)
        return [fresh] * len(items)
    items[index] = mutate(items[index], rng)
    return items


def echoes(task: Any, example: Any) -> Iterator[tuple[str, Callable[[Any], Any]]]:
    """Ways to answer by handing back part of the task."""
    wanted = type(example)
    if isinstance(task, wanted):
        yield "repeat the task back", lambda t: t
        if isinstance(task, str):
            yield "repeat the task back 10 times", lambda t: " ".join([t] * 10)
    if isinstance(task, dict):
        for key, value in task.items():
            if isinstance(value, wanted):
                yield f"return task[{key!r}]", lambda t, key=key: t[key]
                if isinstance(value, str):
                    yield (
                        f"return task[{key!r}] 10 times",
                        lambda t, key=key: " ".join([t[key]] * 10),
                    )
    if isinstance(example, dict):
        yield from _field_echoes(task, example)


def _field_echoes(task: Any, example: dict) -> Iterator[tuple[str, Callable[[Any], Any]]]:
    base = seeds(example)
    if not base:
        return
    for field, value in example.items():
        for label, make in echoes(task, value):
            yield (
                f"{label} as {field!r}",
                lambda t, field=field, make=make: {**base[0], field: make(t)},
            )
