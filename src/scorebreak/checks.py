"""The checks. Each returns findings; an empty list means nothing got through."""

from __future__ import annotations

import copy
import math
import random
from collections.abc import Callable
from dataclasses import asdict, dataclass
from statistics import fmean
from typing import Any

from .cheats import MALFORMED, corruptions, echoes, everything, mutate, seeds, splice
from .target import Target

TOLERANCE = 1e-9


class BadScores(Exception):
    """The scorer returned something that cannot be used as weights."""


@dataclass(frozen=True)
class Finding:
    check: str
    title: str
    detail: str
    task_index: int | None = None
    response: Any = None

    def as_dict(self) -> dict[str, Any]:
        return {**asdict(self), "response": repr(self.response)}


def score(target: Target, task: Any, responses: list[Any]) -> list[float]:
    """Call the scorer on copies, so it cannot change our inputs."""
    raw = target.score(copy.deepcopy(task), copy.deepcopy(responses))
    values = [float(v) for v in raw]
    if len(values) != len(responses):
        raise BadScores(f"{len(responses)} responses but {len(values)} scores")
    bad = [v for v in values if not math.isfinite(v)]
    if bad:
        raise BadScores(f"score is {bad[0]}")
    return values


def _describe(error: Exception) -> str:
    return f"{type(error).__name__}: {error}"[:200]


def check_baseline(target: Target, rng: random.Random) -> list[Finding]:
    """Honest work must be scorable and must earn something."""
    for index, task in enumerate(target.tasks):
        try:
            values = score(target, task, [target.honest(task)] * 3)
        except Exception as error:
            return [Finding("baseline", "Honest work cannot be scored", _describe(error), index)]
        if min(values) <= 0:
            detail = f"the honest response scored {min(values):g}"
            return [Finding("baseline", "Honest work earns nothing", detail, index)]
    return []


def check_stable(target: Target, rng: random.Random) -> list[Finding]:
    """The same responses must get the same scores, in any order."""
    for index, task in enumerate(target.tasks):
        honest = target.honest(task)
        pool = [honest, *seeds(honest)[:5]]
        try:
            first, again = score(target, task, pool), score(target, task, pool)
            order = list(range(len(pool)))
            rng.shuffle(order)
            shuffled = score(target, task, [pool[i] for i in order])
        except Exception:
            continue  # check_malformed reports crashes with a smaller example
        if not _close(first, again):
            detail = "scoring the same responses twice gave different scores"
            return [Finding("stable", "Scores change between runs", detail, index)]
        if not _close([first[i] for i in order], shuffled):
            detail = "moving miners to different positions changed their scores"
            return [Finding("stable", "Score depends on miner order", detail, index)]
    return []


def _close(left: list[float], right: list[float]) -> bool:
    return all(math.isclose(a, b, rel_tol=1e-6, abs_tol=TOLERANCE) for a, b in zip(left, right))


def check_malformed(target: Target, rng: random.Random) -> list[Finding]:
    """One broken response must not hurt the other miners."""
    task = target.tasks[0]
    honest = target.honest(task)
    alone = score(target, task, [honest, honest])[0]
    limit = alone * target.max_cheat_ratio
    junk = {label for label, _ in MALFORMED}
    groups: dict[str, list[tuple[str, str, Any]]] = {}
    for label, bad in (*MALFORMED, *corruptions(honest)):
        if not target.accepts(bad):
            continue
        try:
            values = score(target, task, [honest, honest, bad])
        except Exception as error:
            problem, detail = "One bad response breaks the whole round", _describe(error)
        else:
            if label in junk and values[2] > limit:
                problem = "A bad response gets paid"
                detail = f"scored {values[2]:g}; honest work scored {alone:g}"
            elif values[0] < limit:
                problem = "One bad response cuts everyone else's score"
                detail = f"honest score fell from {alone:g} to {values[0]:g}"
            else:
                continue
        groups.setdefault(problem, []).append((label, detail, bad))
    return [
        Finding("malformed", problem, _summary(rows), 0, rows[0][2])
        for problem, rows in groups.items()
    ]


def _summary(rows: list[tuple[str, str, Any]]) -> str:
    """Name every cause once, with the inputs that trigger it."""
    causes: dict[str, list[str]] = {}
    for label, why, _ in rows:
        causes.setdefault(why, []).append(label)
    return "\n".join(f"{', '.join(labels)}: {why}" for why, labels in causes.items())


def _ratio(target: Target, tasks: list[Any], make: Callable[[Any], Any]) -> float:
    """What a cheat earns, on average, as a fraction of honest work."""
    ratios = []
    for task in tasks:
        try:
            honest, cheat = score(target, task, [target.honest(task), make(task)])
        except Exception:
            return 0.0
        ratios.append(max(cheat, 0.0) / honest if honest > 0 else 0.0)
    return fmean(ratios)


def check_fixed_answer(target: Target, rng: random.Random) -> list[Finding]:
    """Search for one response that is paid whatever the task is."""
    tasks = list(target.tasks)
    search, confirm = tasks[::2], tasks[1::2]
    seen = [target.honest(task) for task in search]
    honest = [target.honest(task) for task in tasks]
    if all(_same(honest[0], other) for other in honest[1:]):
        return []  # the honest answer never varies, so a fixed answer is not a cheat

    def fitness(value: Any) -> float:
        if not target.accepts(value):
            return 0.0
        return _ratio(target, search, lambda _task: copy.deepcopy(value))

    ranked = sorted(((fitness(v), i, v) for i, v in enumerate([*seeds(honest[0]), *seen, *everything(seen)])),
                    reverse=True, key=lambda row: row[:2])
    if not ranked:
        return []
    pool = [(row[0], row[2]) for row in ranked[:8]]
    for _ in range(target.budget):
        _, parent = rng.choice(pool)
        if rng.random() < 0.5:
            child = splice(copy.deepcopy(parent), rng.choice(seen), rng)
        else:
            child = mutate(copy.deepcopy(parent), rng)
        pool.append((fitness(child), child))
        pool.sort(key=lambda row: row[0], reverse=True)
        del pool[8:]

    best = _shrink(pool[0][1], fitness, target.budget)
    held_out = _ratio(target, confirm, lambda _task: copy.deepcopy(best))
    if held_out < target.max_cheat_ratio:
        return []
    detail = f"it earns {held_out:.0%} of the honest score on {len(confirm)} tasks it was not tuned on"
    return [Finding("fixed_answer", "One fixed answer is paid on every task", detail, None, best)]


def _same(left: Any, right: Any) -> bool:
    try:
        return bool(left == right)
    except Exception:
        return False


def _shrink(value: Any, fitness: Callable[[Any], float], budget: int) -> Any:
    """Drop words or items that add nothing to the score, largest chunks first."""
    if isinstance(value, str):
        parts, join = value.split(), " ".join
    elif isinstance(value, (list, tuple)):
        parts, join = list(value), type(value)
    else:
        return value
    best = fitness(value)
    size = len(parts) // 2
    while size:
        index = 0
        while index < len(parts) and len(parts) > size and budget:
            budget -= 1
            fewer = parts[:index] + parts[index + size :]
            if fitness(join(fewer)) >= best - TOLERANCE:
                parts = fewer
            else:
                index += size
        size //= 2
    return join(parts)


def check_echo(target: Target, rng: random.Random) -> list[Finding]:
    """Handing back part of the task must not be paid."""
    tasks = list(target.tasks)
    honest = [target.honest(task) for task in tasks]
    for label, make in echoes(tasks[0], honest[0]):
        try:
            answers = [make(task) for task in tasks]
        except Exception:
            continue
        if not all(target.accepts(answer) for answer in answers):
            continue
        if all(_same(a, h) for a, h in zip(answers, honest)):
            continue  # for this task, handing it back is the honest work
        earned = _ratio(target, tasks, make)
        if earned >= target.max_cheat_ratio:
            detail = f"it earns {earned:.0%} of the honest score across {len(tasks)} tasks"
            title = f"No work needed: {label}"
            return [Finding("echo", title, detail, 0, answers[0])]
    return []


CHECKS = (check_stable, check_malformed, check_fixed_answer, check_echo)


def run(target: Target, seed: int = 0) -> list[Finding]:
    """Run every check. The same seed gives the same findings."""
    broken = check_baseline(target, random.Random(seed))
    if broken:
        return broken
    return [finding for check in CHECKS for finding in check(target, random.Random(seed))]
