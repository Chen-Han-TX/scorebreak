"""Two repairs that fit around an existing scorer without editing it."""

from __future__ import annotations

import copy
import math
from collections.abc import Callable, Sequence
from typing import Any

from .target import BatchScorer


def isolate(score: BatchScorer) -> BatchScorer:
    """Give a response that breaks the scorer 0, and score the others as usual."""

    def attempt(task: Any, responses: list[Any]) -> list[float] | None:
        try:
            raw = score(copy.deepcopy(task), [copy.deepcopy(r) for r in responses])
            values = [float(v) for v in raw]
        except Exception:
            return None
        usable = len(values) == len(responses) and all(map(math.isfinite, values))
        return values if usable else None

    def isolated(task: Any, responses: list[Any]) -> list[float]:
        values = attempt(task, responses)
        if values is not None:
            return values
        good = [i for i, r in enumerate(responses) if attempt(task, [r]) is not None]
        kept = attempt(task, [responses[i] for i in good]) if good else []
        if kept is None:
            raise ValueError("responses that score alone cannot be scored together")
        paid = dict(zip(good, kept))
        return [paid.get(i, 0.0) for i in range(len(responses))]

    return isolated


def pay_above_replay(
    score: BatchScorer, old_answers: Callable[[Any], Sequence[Any]], top: float = 1.0
) -> BatchScorer:
    """Pay only for what beats answers that were already public.

    old_answers returns earlier answers for a task, never the answer to that
    task. The best of them earns 0, a score of `top` still earns `top`, and
    everything between is spread evenly. Use it with scorers that judge each
    response alone; one that ranks miners against each other would rank the old
    answers too.
    """

    def scored(task: Any, responses: list[Any]) -> list[float]:
        old = list(old_answers(task))
        values = [float(v) for v in score(task, [*responses, *old])]
        paid, replayed = values[: len(responses)], values[len(responses) :]
        floor = max(replayed, default=0.0)
        if floor >= top:
            return [0.0] * len(paid)
        return [max(0.0, (v - floor) / (top - floor)) * top for v in paid]

    return scored
