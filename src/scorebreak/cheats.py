"""Responses that take no work: fixed answers and simple copies of the task."""

from __future__ import annotations

import random
from collections.abc import Callable, Iterator
from typing import Any

from .shapes import fields, items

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
    if named := fields(value):
        parts, rebuild = named
        for key, inner in parts.items():
            path = f"{where}[{key!r}]"
            if isinstance(value, dict):
                yield f"{path} missing", {k: v for k, v in value.items() if k != key}
            for label, bad in corruptions(inner, path):
                yield label, rebuild({**parts, key: bad})
    elif listed := items(value):
        parts, rebuild = listed
        yield f"{where} empty", rebuild([])
        if parts:
            yield f"{where} one item short", rebuild(parts[:-1])
            yield f"{where} reversed", rebuild(parts[::-1])
            for label, bad in corruptions(parts[0], f"{where}[0]"):
                yield label, rebuild([bad, *parts[1:]])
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
        cast = int if isinstance(example, int) else float
        return [cast(v) for v in (0, 1, -1, 0.5, 10, 100, 1000)]
    if isinstance(example, str):
        return ["", *WORDS, " ".join(WORDS)]
    if named := fields(example):
        parts, rebuild = named
        columns = {key: seeds(value) or [value] for key, value in parts.items()}
        size = max((len(c) for c in columns.values()), default=0)
        return [rebuild({k: c[i % len(c)] for k, c in columns.items()}) for i in range(size)]
    if listed := items(example):
        parts, rebuild = listed
        inner = seeds(parts[0]) if parts else [0]
        return [rebuild([value] * max(1, len(parts))) for value in inner]
    return []


def everything(seen: list[Any]) -> list[Any]:
    """All answers the cheater has already seen, joined into one."""
    if all(isinstance(value, str) for value in seen):
        return [" ".join(seen)[:MAX_TEXT]]
    listed = [items(value) for value in seen]
    if listed and all(listed):
        rebuild = listed[0][1]
        return [rebuild([item for parts, _ in listed for item in parts][:MAX_ITEMS])]
    return []


def splice(value: Any, donor: Any, rng: random.Random) -> Any:
    """Add a piece of an answer the cheater has already seen."""
    if isinstance(value, str) and isinstance(donor, str) and donor.split():
        return f"{value} {rng.choice(donor.split())}".strip()[:MAX_TEXT]
    named, other = fields(value), fields(donor)
    if named and other:
        shared = [key for key in named[0] if key in other[0]]
        if not shared:
            return value
        key = rng.choice(shared)
        return named[1]({**named[0], key: splice(named[0][key], other[0][key], rng)})
    listed, extra = items(value), items(donor)
    if listed and extra and extra[0]:
        return listed[1]([*listed[0], rng.choice(extra[0])][:MAX_ITEMS])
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
    if (named := fields(value)) and named[0]:
        key = rng.choice(list(named[0]))
        return named[1]({**named[0], key: mutate(named[0][key], rng)})
    if listed := items(value):
        return listed[1](_mutate_items(listed[0], rng))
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


def _mutate_items(parts: list[Any], rng: random.Random) -> list[Any]:
    if not parts:
        return [0]
    index = rng.randrange(len(parts))
    move = rng.randrange(4)
    if move == 0:
        return (parts + parts)[:MAX_ITEMS]
    if move == 1 and len(parts) > 1:
        return parts[:index] + parts[index + 1 :]
    if move == 2:
        fresh = mutate(parts[index], rng)
        return [fresh] * len(parts)
    parts[index] = mutate(parts[index], rng)
    return parts


def echoes(shown: Any, example: Any) -> Iterator[tuple[str, Callable[[Any], Any]]]:
    """Ways to answer by handing back part of what the miner was shown."""
    wanted = type(example)
    if isinstance(shown, wanted):
        yield "repeat the task back", lambda s: s
        if isinstance(shown, str):
            yield "repeat the task back 10 times", lambda s: " ".join([s] * 10)
    parts = fields(shown)
    for key, value in (parts[0] if parts else {}).items():
        if isinstance(value, wanted):
            yield f"return task[{key!r}]", lambda s, key=key: fields(s)[0][key]
            if isinstance(value, str):
                yield (
                    f"return task[{key!r}] 10 times",
                    lambda s, key=key: " ".join([fields(s)[0][key]] * 10),
                )
    named, base = fields(example), seeds(example)
    if not named or not base:
        return
    start, rebuild = fields(base[0])[0], named[1]
    for field, value in named[0].items():
        for label, make in echoes(shown, value):
            yield (
                f"{label} as {field!r}",
                lambda s, field=field, make=make: rebuild({**start, field: make(s)}),
            )
