import json
import random
import subprocess
import sys

import pytest

from examples.leaky import PRICES, QUESTIONS, forecast, length, overlap, sound
from scorebreak import Target, per_response, run
from scorebreak.cli import main


def names(target, seed=0):
    return {f.check for f in run(target, seed)}


@pytest.mark.parametrize("seed", range(5))
def test_sound_scorer_has_no_findings(seed):
    assert run(sound, seed) == []


@pytest.mark.parametrize("seed", range(5))
def test_length_scorer_is_cheated_by_a_fixed_answer(seed):
    found = [f for f in run(length, seed) if f.check == "fixed_answer"]
    assert len(found) == 1
    assert found[0].response not in {t["answer"] for t in QUESTIONS}


def test_forecast_lets_one_miner_break_the_round():
    found = [f for f in run(forecast) if f.check == "malformed"]
    assert [f.title for f in found] == ["One bad response breaks the whole round"]
    assert "NaN" in found[0].detail and "None" in found[0].detail


def test_forecast_pays_for_repeating_the_last_price():
    honest_field = Target(
        per_response(lambda t, r: 1 / (1 + abs(r - t["next"])) if isinstance(r, float) else 0.0),
        PRICES, lambda t: t["next"], "inverse error", lambda t: {"last": t["last"]})
    assert "echo" in names(honest_field)


def test_word_overlap_pays_for_repeating_the_question():
    assert "echo" in names(overlap)


def test_accepts_keeps_impossible_responses_out():
    assert "malformed" not in names(length)
    assert "malformed" in names(overlap)


def test_one_broken_field_is_found():
    def scorer(task, response):
        return 1.0 if response["a"]["size"] == task else 0.0
    target = Target(per_response(scorer), [1, 2, 3, 4], lambda t: {"a": {"size": t}},
                    accepts=lambda r: isinstance(r, dict) and bool(r))
    detail = run(target)[0].detail
    assert "response['a']['size'] missing: KeyError: 'size'" in detail


def test_order_and_randomness_are_reported():
    tasks = [1, 2, 3, 4]
    by_order = Target(lambda t, rs: [1 / (i + 1) for i in range(len(rs))], tasks, lambda t: t)
    rng = random.Random(1)
    noisy = Target(lambda t, rs: [1 + rng.random() for _ in rs], tasks, lambda t: t)
    assert "Score depends on miner order" in [f.title for f in run(by_order)]
    assert "Scores change between runs" in [f.title for f in run(noisy)]


def test_honest_work_scoring_zero_stops_the_run():
    zero = Target(lambda t, rs: [0.0] * len(rs), [1, 2, 3, 4], lambda t: t)
    assert [f.check for f in run(zero)] == ["baseline"]


def test_wrong_number_of_scores_is_reported():
    short = Target(lambda t, rs: [1.0], [1, 2, 3, 4], lambda t: t)
    assert "3 responses but 1 scores" in run(short)[0].detail


def test_scorer_cannot_change_our_inputs():
    def greedy(task, responses):
        task.clear()
        return [1.0 if r == "x" else 0.0 for r in responses]
    tasks = [{"q": i} for i in range(4)]
    run(Target(greedy, tasks, lambda t: "x"))
    assert tasks == [{"q": i} for i in range(4)]


def test_same_seed_gives_same_findings():
    assert run(overlap, 3) == run(overlap, 3)


def test_too_few_tasks_is_refused():
    with pytest.raises(ValueError):
        Target(lambda t, rs: rs, [1], lambda t: t)


def test_cli_json_and_exit_codes(capsys):
    assert main(["examples.leaky:sound", "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == []
    assert main(["examples.leaky:overlap", "--json"]) == 1
    assert json.loads(capsys.readouterr().out)


def test_written_test_fails_on_the_broken_scorer(tmp_path):
    path = tmp_path / "test_generated.py"
    main(["examples.leaky:length", "--write-test", str(path)])
    done = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
                           "-c", "pyproject.toml", "--rootdir", ".", str(path)],
                          capture_output=True, text=True)
    assert done.returncode == 1 and "a fixed answer earns" in done.stdout


def test_official_subnet_template_holds_up():
    pytest.importorskip("numpy")
    from examples.subnet_template.target import template
    assert run(template) == []


def test_markdown_report_is_appended(tmp_path):
    report = tmp_path / "summary.md"
    report.write_text("before\n")
    main(["examples.leaky:sound", "--markdown", str(report)])
    main(["examples.leaky:length", "--markdown", str(report)])
    text = report.read_text()
    assert text.startswith("before") and "Nothing got through" in text and "| fixed_answer |" in text
