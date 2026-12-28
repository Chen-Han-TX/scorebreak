# Scorebreak

Scorebreak attacks your Bittensor subnet's own scoring function and shows you the answers that get paid without doing the work.

You give it the scorer, some tasks, and what an honest miner would answer. It searches for cheats and checks them on tasks it did not search on. It can then write a pytest that replays what it found, and it has two ready-made repairs.

[Watch the demo (about 2 minutes)](docs/demo.mp4)

## What it found in a real scorer

[`opentensor/ocr_subnet`](https://github.com/opentensor/ocr_subnet) is Bittensor's tutorial subnet: miners read text from an invoice image. Scorebreak ran its `reward.py` unmodified.

| Miner | Share of a perfect score |
|---|---|
| Sends the same answer every time, never opens the image | **94%** |
| Reads all text and positions perfectly but leaves out fonts, as the tutorial miner does | 67% |

The cheat joins the answers to six old invoices and sends them all. It works because `reward.py` does not charge for extra sections. The 94% was measured on six other invoices.

One response with a missing font size also raises `KeyError` inside `get_rewards`, so no miner in that round is scored.

### Then we repaired it

[`repaired.py`](examples/ocr_subnet/repaired.py) wraps the same scorer in three steps. We ran Scorebreak again after each one.

| | Best cheat found | One bad response stops the round | Miner with 5% of letters wrong | Miner without fonts |
|---|---|---|---|---|
| Original | 94% | yes | 98% | 67% |
| 1. Isolate bad responses | 94% | no | 98% | 67% |
| 2. Charge for extra sections | 64% | no | 98% | 67% |
| 3. Pay only above replayed answers | none found | no | 87% | 0% |

Step 3 has a cost. A miner without fonts scores below a copied old invoice, so it stops being paid. Whether that is right is the subnet owner's choice.

The [OCR job in CI](https://github.com/Chen-Han-TX/scorebreak/actions/workflows/ci.yml) prints the full report for every step. The repository sets no default weights, so text, position and font count equally, and response time is left out.

Scorebreak finds nothing in the [official subnet template](examples/subnet_template/target.py), which asks for an exact answer.

## Try it

You need [uv](https://docs.astral.sh/uv/). Nothing here uses a wallet or a key, and only installing needs a network.

```bash
uv run scorebreak examples.leaky:length      # a scorer that rewards long answers
uv run scorebreak examples.leaky:sound       # a scorer that holds up
uv run --group ocr scorebreak examples.ocr_subnet.target:ocr   # about a minute; installs torch
```

## Use it on your subnet

```python
from scorebreak import Target, per_response

target = Target(
    score=per_response(my_reward),          # my_reward(task, response) -> float
    tasks=tasks,                            # at least 4; more is better
    honest=lambda task: task["answer"],     # what a miner doing the work returns
    visible=lambda task: task["question"],  # what miners are sent
    accepts=lambda r: isinstance(r, str),   # what your synapse lets through
)
```

If your scorer compares miners with each other, pass `score(task, responses) -> list of floats` directly. It may be async. Responses can be text, numbers, lists, dicts, dataclasses, pydantic models or one-dimensional NumPy arrays.

```bash
scorebreak my_subnet.checks:target
scorebreak my_subnet.checks:target --write-test tests/test_scorer.py
```

It exits with 0 if nothing got through, 1 if something did, and 2 if the search ran out of time. The written test replays the exact response where it can be written down as Python, and otherwise runs the check again.

### In GitHub Actions

```yaml
- uses: Chen-Han-TX/scorebreak@main
  with:
    target: my_subnet.checks:target
```

Install your subnet's own dependencies in an earlier step. The report appears in the job summary.

### Repairs

```python
from scorebreak import isolate, pay_above_replay

score = isolate(score)                          # a response that breaks the scorer gets 0
score = pay_above_replay(score, old_answers)    # what an old answer earns becomes 0
```

`pay_above_replay` is for scorers that judge each response alone.

## What it checks

| Check | Question |
|---|---|
| `baseline` | Is honest work scored, and paid? |
| `stable` | Do the same responses get the same scores, in any order? |
| `malformed` | Can one broken response stop the round, get paid, or take away other miners' pay? |
| `fixed_answer` | Is there one answer that is paid on tasks it was not tuned on? |
| `echo` | Is handing back part of the task paid? |

A cheat is measured against what a miner earns when everyone is honest. It is reported from half of that; change it with `max_cheat_ratio`.

## Limits

- No findings means this search found nothing. It does not prove the scorer is safe.
- It tests the scorer's output only. What miners finally earn also depends on stake, weights and Yuma Consensus. For those, use a simulator such as [yumalab](https://github.com/Alkaid472/yumalab) or [Windtunnel](https://github.com/lcbasu/bittensor-windtunnel).
- It calls your scorer thousands of times. Replace paid model calls with recorded ones, or lower `budget` and `seconds`.
- If it finds a problem in a live subnet you do not run, tell the owner privately.

## How it was made

Built for the 2026 Bittensor Global Hackathon, with AI writing most of the code. The demo narration is a synthetic voice.

## Licence

MIT. Two example scorers are copied unmodified, both also MIT: `examples/ocr_subnet/reward.py` from `opentensor/ocr_subnet` at `f9c3db6`, and `examples/subnet_template/reward.py` from `RaoFoundation/bittensor-subnet-template` at `539b77c`.
