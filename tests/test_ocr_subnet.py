"""Checks the README's claim about the OCR subnet without using the search."""

import copy
from statistics import fmean

import pytest

for package in ("editdistance", "scipy", "torch"):
    pytest.importorskip(package)

from examples.ocr_subnet.repaired import step2, step3
from examples.ocr_subnet.target import ocr, score


def earned(labels, response):
    return score(copy.deepcopy(labels), [copy.deepcopy(response)])[0]


def test_old_answers_beat_a_perfect_miner_that_omits_fonts():
    old, new = ocr.tasks[::2], ocr.tasks[1::2]
    replay = [section for labels in old for section in labels]
    no_font = [[{k: s[k] for k in ("text", "position")} for s in labels] for labels in new]
    cheat = fmean(earned(labels, replay) for labels in new)
    honest = fmean(earned(labels, answer) for labels, answer in zip(new, no_font))
    assert cheat == pytest.approx(0.943, abs=1e-3)
    assert honest == pytest.approx(2 / 3, abs=1e-3)


def test_repairs_stop_the_replay_and_still_pay_perfect_work():
    old, new = ocr.tasks[::2], ocr.tasks[1::2]
    replay = [section for labels in old for section in labels]
    for step, most in ((step2, 0.15), (step3, 0.0)):
        paid = [step.score(labels, [labels, replay]) for labels in new]
        assert fmean(p[0] for p in paid) == pytest.approx(1.0)
        assert fmean(p[1] for p in paid) <= most


def test_last_repair_stops_paying_a_miner_without_fonts():
    new = ocr.tasks[1::2]
    no_font = [[{k: s[k] for k in ("text", "position")} for s in labels] for labels in new]
    assert fmean(step3.score(t, [r])[0] for t, r in zip(new, no_font)) == pytest.approx(0, abs=0.005)
