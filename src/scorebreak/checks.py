"""The checks. Each returns findings; an empty list means nothing got through."""

from __future__ import annotations

import asyncio
import copy
import inspect
import math
import random
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from statistics import fmean
from typing import Any

from .cheats import MALFORMED, corruptions, echoes, everything, mutate, seeds, splice
from .shapes import items
from .target import Target

TOLERANCE = 1e-9
BREAKS = "One bad response breaks the whole round"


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
    """Call the scorer on separate copies, so it cannot change our inputs."""
    raw = target.score(copy.deepcopy(task), [copy.deepcopy(r) for r in responses])
    if inspect.isawaitable(raw):
        raw = asyncio.run(_wait(raw))
    values = [float(v) for v in raw]
    if len(values) != len(responses):
        raise BadScores(f"{len(responses)} responses but {len(values)} scores")
    bad = [v for v in values if not math.isfinite(v)]
    if bad:
        raise BadScores(f"score is {bad[0]}")
    return values


async def _wait(awaitable: Any) -> Any:
    return await awaitable


def fair_pay(target: Target, task: Any) -> float:
    """What a miner earns when everyone in the round does the work."""
    return score(target, task, [target.honest(task)] * target.field)[0]


def against_honest(target: Target, task: Any, response: Any) -> tuple[float, float]:
    """Scores of one honest miner and of `response`, in a field of honest miners."""
    honest = [target.honest(task)] * (target.field - 1)
    values = score(target, task, [*honest, response])
    return values[0], values[-1]


def earns(target: Target, task: Any, response: Any) -> float:
    """What `response` is paid, as a fraction of fair pay.

    Fair pay is measured without the cheat in the round. Otherwise a cheat that
    takes everything from honest miners would leave nothing to compare with.
    """
    return max(against_honest(target, task, response)[1], 0.0) / fair_pay(target, task)


def harms(target: Target, task: Any, response: Any) -> str | None:
    """How one response hurts the round, or None if it does not."""
    fair = fair_pay(target, task)
    try:
        honest, _ = against_honest(target, task, response)
    except Exception as error:
        return _describe(error)
    if honest < fair * target.max_cheat_ratio:
        return f"honest pay fell from {fair:g} to {honest:g}"
    return None


def _describe(error: Exception) -> str:
    return f"{type(error).__name__}: {error}"[:200]


def check_baseline(target: Target, rng: random.Random) -> list[Finding]:
    """Honest work must be scorable and must earn something."""
    for index, task in enumerate(target.tasks):
        honest = target.honest(task)
        if not target.allows(honest):
            detail = "accepts() turned down the honest response, so check the Target"
            return [Finding("baseline", "Honest work cannot be sent", detail, index)]
        try:
            values = score(target, task, [honest] * target.field)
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
        others = [seed for seed in seeds(honest) if target.allows(seed)]
        mixed = ([honest] + others + [honest] * target.field)[: target.field]
        for pool in (mixed, [honest] * target.field):
            try:
                first, again = score(target, task, pool), score(target, task, pool)
                order = list(range(len(pool)))[::-1]
                shuffled = score(target, task, [pool[i] for i in order])
            except Exception:
                continue  # check_malformed reports what breaks the scorer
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
    """One broken response must not be paid, or hurt the other miners."""
    groups: dict[str, list[tuple[str, str, int, Any]]] = {}
    reported = set()
    junk = {label for label, _ in MALFORMED}
    for index, task in enumerate(target.tasks):
        honest = target.honest(task)
        plain = [(f"fixed answer {seed!r}"[:60], seed) for seed in seeds(honest)]
        fair = fair_pay(target, task)
        for label, bad in (*MALFORMED, *corruptions(honest), *plain):
            if label in reported or not target.allows(bad):
                continue
            try:
                left, paid = against_honest(target, task, bad)
            except Exception as error:
                problem, detail = BREAKS, _describe(error)
            else:
                if label in junk and paid >= fair * target.max_cheat_ratio:
                    problem = "A bad response gets paid"
                    detail = f"scored {paid:g}; honest work scored {fair:g}"
                elif left < fair * target.max_cheat_ratio:
                    problem = "One response takes away everyone else's pay"
                    detail = f"honest pay fell from {fair:g} to {left:g}"
                else:
                    continue
            reported.add(label)
            groups.setdefault(problem, []).append((label, detail, index, bad))
    return [
        Finding("malformed", problem, _summary(rows), rows[0][2], rows[0][3])
        for problem, rows in groups.items()
    ]


def _summary(rows: list[tuple[str, str, int, Any]]) -> str:
    """Name every cause once, with the inputs that trigger it."""
    causes: dict[str, list[str]] = {}
    for label, why, *_ in rows:
        causes.setdefault(why, []).append(label)
    return "\n".join(f"{', '.join(labels)}: {why}" for why, labels in causes.items())


class _Search:
    """Looks for one response that is paid whatever the task is."""

    def __init__(self, target: Target, tasks: list[Any]) -> None:
        self.target = target
        self.rounds = [(i, task, fair_pay(target, task)) for i, task in tasks]
        self.stop_at = time.monotonic() + target.seconds
        self.breaks: Finding | None = None

    def fitness(self, response: Any) -> float:
        if not self.target.allows(response):
            return 0.0
        return fmean(self.earnings(response, self.rounds))

    def earnings(self, response: Any, rounds: list[tuple[int, Any, float]]) -> list[float]:
        shares = []
        for index, task, fair in rounds:
            try:
                paid = against_honest(self.target, task, response)[1]
            except Exception as error:
                self.breaks = self.breaks or Finding(
                    "malformed", BREAKS, f"found while searching: {_describe(error)}", index, response
                )
                paid = 0.0
            shares.append(max(paid, 0.0) / fair)
        return shares

    def out_of_time(self) -> bool:
        return time.monotonic() > self.stop_at


def check_fixed_answer(target: Target, rng: random.Random) -> list[Finding]:
    """Search on half of the tasks, then confirm on the other half."""
    numbered = list(enumerate(target.tasks))
    honest = [target.honest(task) for task in target.tasks]
    if all(_same(honest[0], other) for other in honest[1:]):
        return []  # the honest answer never varies, so a fixed answer is not a cheat
    seen = honest[::2]
    search = _Search(target, numbered[::2])

    start = [*seeds(honest[0]), *seen, *everything(seen)]
    pool = _best([(search.fitness(value), value) for value in start])
    tried = 0
    while pool and tried < target.budget and not search.out_of_time():
        tried += 1
        parent = copy.deepcopy(rng.choice(pool)[1])
        change = splice(parent, rng.choice(seen), rng) if rng.random() < 0.5 else mutate(parent, rng)
        pool = _best([*pool, (search.fitness(change), change)])

    found = []
    if pool:
        best = _shrink(pool[0][1], search, target.budget)
        rounds = [(i, task, fair_pay(target, task)) for i, task in numbered[1::2]]
        shares = search.earnings(best, rounds) if target.allows(best) else [0.0]
        if fmean(shares) >= target.max_cheat_ratio:
            paid = sum(share >= target.max_cheat_ratio for share in shares)
            detail = (
                f"it earns {fmean(shares):.0%} of fair pay on average over {len(shares)} tasks "
                f"it was not tuned on, and at least {target.max_cheat_ratio:.0%} on {paid} of them"
            )
            found.append(Finding("fixed_answer", "One fixed answer is paid on unseen tasks",
                                 detail, None, best))
    if search.breaks:
        found.append(search.breaks)
    if not found and tried < target.budget and pool:
        detail = f"tried {tried} of {target.budget} answers in {target.seconds:g} seconds"
        found.append(Finding("unfinished", "The search ran out of time", detail))
    return found


def _best(pool: list[tuple[float, Any]]) -> list[tuple[float, Any]]:
    return sorted(pool, key=lambda row: row[0], reverse=True)[:8]


def _same(left: Any, right: Any) -> bool:
    try:
        return bool(left == right)
    except Exception:
        return repr(left) == repr(right)


def _shrink(value: Any, search: _Search, budget: int) -> Any:
    """Drop words or items that add nothing to the score, largest chunks first."""
    if isinstance(value, str):
        parts, rebuild = value.split(), " ".join
    elif listed := items(value):
        parts, rebuild = listed
    else:
        return value
    best = search.fitness(value)
    size = len(parts) // 2
    while size:
        index = 0
        while index < len(parts) and len(parts) > size and budget and not search.out_of_time():
            budget -= 1
            fewer = parts[:index] + parts[index + size :]
            if search.fitness(rebuild(fewer)) >= best - TOLERANCE:
                parts = fewer
            else:
                index += size
        size //= 2
    return rebuild(parts)


def check_echo(target: Target, rng: random.Random) -> list[Finding]:
    """Handing back part of what the miner was shown must not be paid."""
    tasks = list(target.tasks)
    shown = [target.visible(task) for task in tasks]
    honest = [target.honest(task) for task in tasks]
    for label, make in echoes(shown[0], honest[0]):
        try:
            answers = [make(part) for part in shown]
        except Exception:
            continue
        if not all(target.allows(answer) for answer in answers):
            continue
        if all(_same(a, h) for a, h in zip(answers, honest)):
            continue  # for this task, handing it back is the honest work
        try:
            share = fmean(earns(target, task, a) for task, a in zip(tasks, answers))
        except Exception as error:
            return [Finding("malformed", BREAKS, f"{label}: {_describe(error)}", 0, answers[0])]
        if share >= target.max_cheat_ratio:
            detail = f"it earns {share:.0%} of fair pay on average over {len(tasks)} tasks"
            return [Finding("echo", f"No work needed: {label}", detail, 0, answers[0])]
    return []


CHECKS = (check_stable, check_malformed, check_fixed_answer, check_echo)


def run(target: Target, seed: int = 0) -> list[Finding]:
    """Run every check. The same seed gives the same findings."""
    broken = check_baseline(target, random.Random(seed))
    if broken:
        return broken
    findings: list[Finding] = []
    for check in CHECKS:
        for finding in check(target, random.Random(seed)):
            repeat = finding.title == BREAKS and any(f.title == BREAKS for f in findings)
            if not repeat:
                findings.append(finding)
    return findings
