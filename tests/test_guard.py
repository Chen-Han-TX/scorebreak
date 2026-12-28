import math

import pytest

from scorebreak import Target, isolate, pay_above_replay, per_response, run


def words(task, response):
    want = set(task.split())
    return len(want & set(response.split())) / len(want)


def test_isolate_scores_the_others():
    score = isolate(per_response(words))
    assert score("a b", ["a b", None, "a"]) == [1.0, 0.0, 0.5]


def test_isolate_handles_a_response_that_poisons_the_batch():
    def relative(task, responses):
        errors = [abs(r - task) for r in responses]
        return [1 - e / (max(errors) or 1) for e in errors]
    assert isolate(relative)(5.0, [5.0, 7.0, math.nan]) == [1.0, 0.0, 0.0]


def test_isolate_keeps_a_working_scorer_unchanged():
    score = per_response(words)
    assert isolate(score)("a b", ["a", "b c"]) == score("a b", ["a", "b c"])


def test_isolate_when_every_response_is_bad():
    assert isolate(per_response(words))("a", [None, 3]) == [0.0, 0.0]


def test_replay_earns_nothing_and_the_right_answer_keeps_its_score():
    score = pay_above_replay(per_response(words), lambda task: ["a b x"])
    assert score("a b c d", ["a b x", "a b c d", "a b c"]) == [0.0, 1.0, 0.5]


def test_no_old_answers_changes_nothing():
    score = pay_above_replay(per_response(words), lambda task: [])
    assert score("a b", ["a"]) == [0.5]


@pytest.mark.parametrize("seed", range(3))
def test_guards_close_what_scorebreak_found(seed):
    tasks = [f"invoice total {n} dollars due {n * 7} days" for n in range(10, 18)]
    leaky = Target(per_response(words), tasks, lambda t: t, visible=lambda t: None,
                   accepts=lambda r: r is None or isinstance(r, str))
    found = {f.check for f in run(leaky, seed)}
    assert {"malformed", "fixed_answer"} <= found
    fixed = Target(pay_above_replay(isolate(leaky.score), lambda t: [o for o in tasks if o != t]),
                   tasks, lambda t: t, visible=leaky.visible, accepts=leaky.accepts)
    assert run(fixed, seed) == []
