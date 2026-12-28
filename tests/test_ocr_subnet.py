"""Checks the README's claim about the OCR subnet without using the search."""

import copy
from statistics import fmean

import pytest

for package in ("editdistance", "scipy", "torch"):
    pytest.importorskip(package)

from examples.ocr_subnet.target import ocr, score


def earned(labels, response):
    return score(copy.deepcopy(labels), [copy.deepcopy(response)])[0]


def test_old_answers_beat_a_perfect_miner_that_omits_fonts():
    old, new = ocr.tasks[::2], ocr.tasks[1::2]
    replay = [section for labels in old for section in labels]
    no_font = [[{k: s[k] for k in ("text", "position")} for s in labels] for labels in new]
    cheat = fmean(earned(labels, replay) for labels in new)
    honest = fmean(earned(labels, answer) for labels, answer in zip(new, no_font))
    assert cheat > 0.9
    assert honest == pytest.approx(2 / 3, abs=1e-3)
