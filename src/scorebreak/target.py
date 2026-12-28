"""What Scorebreak needs to know about a scoring function."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

BatchScorer = Callable[[Any, list[Any]], Sequence[float]]


@dataclass(frozen=True)
class Target:
    """A scorer, some tasks, and a miner that does the work honestly.

    score:  takes one task and every miner's response, returns one score each.
    tasks:  at least four; half are used to search, half to confirm.
    honest: returns the response a miner doing real work would give.
    max_cheat_ratio: a response made without doing the work may earn at most
        this fraction of the honest score.
    budget: how many candidate answers the search tries.
    accepts: says whether a response could reach the scorer at all, for example
        because it passes the synapse's type validation. Others are not tried.
    """

    score: BatchScorer
    tasks: Sequence[Any]
    honest: Callable[[Any], Any]
    name: str = "scorer"
    max_cheat_ratio: float = 0.5
    budget: int = 600
    accepts: Callable[[Any], bool] = lambda response: True

    def __post_init__(self) -> None:
        if len(self.tasks) < 4:
            raise ValueError("Target needs at least 4 tasks")
        if not 0 < self.max_cheat_ratio <= 1:
            raise ValueError("max_cheat_ratio must be in (0, 1]")


def per_response(fn: Callable[[Any, Any], float]) -> BatchScorer:
    """Adapt a scorer that sees one response at a time."""

    def score(task: Any, responses: list[Any]) -> list[float]:
        return [fn(task, response) for response in responses]

    return score
