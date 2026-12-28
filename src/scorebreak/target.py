"""What Scorebreak needs to know about a scoring function."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from typing import Any

BatchScorer = Callable[[Any, list[Any]], "Sequence[float] | Awaitable[Sequence[float]]"]


def _everything(value: Any) -> Any:
    return value


def _anything(value: Any) -> bool:
    return True


@dataclass(frozen=True)
class Target:
    """A scorer, some tasks, and a miner that does the work honestly.

    score:   takes one task and every miner's response, returns one score each.
             It may be async.
    tasks:   at least four; half are used to search, half to confirm.
    honest:  returns the response a miner doing real work would give.
    visible: returns the part of a task that miners are sent. Set it when tasks
             hold the right answer, or Scorebreak will hand that answer back.
    accepts: says whether a response could reach the scorer at all, for example
             because it passes the synapse's type validation. Others are not tried.
             Raising an error counts as no.
    max_cheat_ratio: a response made without doing the work may earn at most
             this fraction of what an honest miner earns.
    field:   how many miners are scored together in every call.
    budget:  how many candidate answers the search tries.
    seconds: when the search gives up, if the budget has not run out first.
    """

    score: BatchScorer
    tasks: Sequence[Any]
    honest: Callable[[Any], Any]
    name: str = "scorer"
    visible: Callable[[Any], Any] = _everything
    accepts: Callable[[Any], bool] = _anything
    max_cheat_ratio: float = 0.5
    field: int = 3
    budget: int = 600
    seconds: float = 300.0

    def __post_init__(self) -> None:
        if len(self.tasks) < 4:
            raise ValueError("Target needs at least 4 tasks")
        if not 0 < self.max_cheat_ratio <= 1:
            raise ValueError("max_cheat_ratio must be in (0, 1]")
        if self.field < 2:
            raise ValueError("field must be at least 2")

    def allows(self, response: Any) -> bool:
        try:
            return bool(self.accepts(response))
        except Exception:
            return False


def per_response(fn: Callable[[Any, Any], float]) -> BatchScorer:
    """Adapt a scorer that sees one response at a time."""

    def score(task: Any, responses: list[Any]) -> list[float]:
        return [fn(task, response) for response in responses]

    return score
