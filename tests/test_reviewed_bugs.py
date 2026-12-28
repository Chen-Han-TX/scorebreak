"""Scorers that once fooled Scorebreak or made it report a problem that was not there."""

import random
from dataclasses import dataclass

import pytest

from scorebreak import Target, run

TASKS = list("abcd")


def is_text(response):
    return isinstance(response, str)


def exact(task, responses):
    return [float(r == task) for r in responses]


def probe(score, honest=str, accepts=is_text, tasks=TASKS, **more):
    return run(Target(score, tasks, honest, accepts=accepts, **more))


def titles(findings):
    return " | ".join(f.title for f in findings)


def test_exact_match_is_sound():
    assert probe(exact) == []


def test_cheat_that_takes_everything_from_honest_miners():
    def score(task, responses):
        return [float(r == "yes" or (r == task and "yes" not in responses)) for r in responses]
    found = titles(probe(score))
    assert "fixed answer is paid" in found and "takes away everyone else's pay" in found


def test_crash_on_a_later_task():
    def score(task, responses):
        if task == "b" and "" in responses:
            raise ZeroDivisionError
        return exact(task, responses)
    assert "breaks the whole round" in titles(probe(score))


def test_noise_is_found_when_some_answers_are_not_accepted():
    def score(task, responses):
        return [float(r == task) + random.random() * 0.01 if r else 1 / 0 for r in responses]
    found = probe(score, accepts=lambda r: is_text(r) and bool(r))
    assert "Scores change between runs" in titles(found)


def test_scorer_that_needs_a_minimum_number_of_miners():
    def score(task, responses):
        if len(responses) < 5:
            raise ValueError("need 5 miners")
        return exact(task, responses)
    assert probe(score, field=5) == []
    assert "need 5 miners" in probe(score)[0].detail


def test_private_answers_are_not_handed_to_the_cheat():
    target = Target(lambda t, rs: [float(r.startswith(t["answer"])) for r in rs],
                    [{"answer": x, "id": i} for i, x in enumerate("abcd")],
                    lambda t: f"{t['answer']}{t['id']}", visible=lambda t: {"id": t["id"]},
                    accepts=is_text)
    assert run(target) == []


@dataclass(frozen=True)
class Answer:
    x: str


def test_dataclass_responses_are_searched():
    found = probe(lambda t, rs: [float(r.x in (t, "")) for r in rs], Answer,
                  lambda r: isinstance(r, Answer))
    assert [f.response for f in found if f.check == "fixed_answer"] == [Answer("")]


def test_dict_holding_a_dataclass():
    found = probe(lambda t, rs: [float(r["x"] == t) for r in rs],
                  lambda t: {"x": t, "y": Answer(t)}, lambda r: isinstance(r, dict) and "x" in r, visible=lambda t: None)
    assert found == []


def test_scorer_that_empties_the_responses():
    assert probe(lambda t, rs: [float(r.pop("x", None) == t) for r in rs],
                 lambda t: {"x": t}, lambda r: isinstance(r, dict)) == []


def test_report_says_how_many_tasks_were_paid():
    found = probe(exact, tasks=list("aaab"))
    assert "at least 50% on 1 of them" in found[0].detail


def test_async_scorer():
    async def score(task, responses):
        return exact(task, responses)
    assert probe(score) == []


def test_slow_scorer_is_reported_as_unfinished():
    assert [f.check for f in probe(exact, seconds=0)] == ["unfinished"]


def test_target_that_rejects_its_own_honest_answer():
    assert "check the Target" in probe(exact, accepts=lambda r: False)[0].detail


def test_numpy_scores_and_responses():
    np = pytest.importorskip("numpy")
    def score(task, responses):
        return np.array([1 / (1 + np.abs(r - task).sum()) for r in responses])
    tasks = [np.array([i, i * 2.0, 100.0 * i]) for i in range(1, 6)]
    found = run(Target(score, tasks, lambda t: t, visible=lambda t: None,
                       accepts=lambda r: isinstance(r, np.ndarray) and r.shape == (3,)
                       and np.isfinite(r.astype(float)).all()))
    assert found == []


def test_pydantic_responses_are_searched():
    pydantic = pytest.importorskip("pydantic")
    class Reply(pydantic.BaseModel):
        x: str
    found = probe(lambda t, rs: [float(r.x in (t, "")) for r in rs], lambda t: Reply(x=t),
                  lambda r: isinstance(r, Reply))
    assert [f.response for f in found if f.check == "fixed_answer"] == [Reply(x="")]
