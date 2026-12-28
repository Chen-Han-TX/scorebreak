# Scorebreak

Scorebreak attacks your Bittensor subnet's own scoring function and shows you the answers that get paid without doing the work.

You give it the scorer, some tasks, and what an honest miner would answer. It searches for cheats, checks them on tasks it did not search on, and can write a failing pytest for what it finds.

[Watch the demo (under 2 minutes)](docs/demo.mp4)

## What it found in a real scorer

[`opentensor/ocr_subnet`](https://github.com/opentensor/ocr_subnet) is Bittensor's tutorial subnet: miners read text from an invoice image. Scorebreak ran its `reward.py` unmodified.

| Miner | Share of a perfect score |
|---|---|
| Sends the same answer every time, never opens the image | **94%** |
| Reads all text and positions perfectly but leaves out fonts, as the tutorial miner does | 67% |

The cheat joins the answers to six old invoices and sends them all. It works because `reward.py` does not charge for extra sections. The 94% was measured on six other invoices.

Scorebreak also found that one response with a missing font size raises `KeyError` inside `get_rewards`, so no miner in that round is scored.

`tests/test_ocr_subnet.py` checks the table without using the search. The repository sets no default weights, so text, position and font count equally, and response time is left out.

## Try it

You need [uv](https://docs.astral.sh/uv/). There is no wallet, key or network connection involved.

```bash
uv run scorebreak examples.leaky:length      # a scorer that rewards long answers
uv run scorebreak examples.leaky:sound       # a scorer that holds up
uv run --group ocr scorebreak examples.ocr_subnet.target:ocr   # about a minute; installs torch
```

## Use it on your subnet

```python
from scorebreak import Target, per_response

target = Target(
    score=per_response(my_reward),       # my_reward(task, response) -> float
    tasks=tasks,                         # at least 4; more is better
    honest=lambda task: task["answer"],  # what a miner doing the work returns
    accepts=lambda r: isinstance(r, str),  # what your synapse lets through
)
```

If your scorer compares miners with each other, pass `score(task, responses) -> list of floats` directly.

```bash
scorebreak my_subnet.checks:target                                # exit code 1 if anything got through
scorebreak my_subnet.checks:target --write-test tests/test_scorer.py
```

The written test fails until the scorer is fixed, then guards against the problem coming back.

## What it checks

| Check | Question |
|---|---|
| `baseline` | Is honest work scored, and paid? |
| `stable` | Do the same responses get the same scores, in any order? |
| `malformed` | Can one broken response stop the round or hurt other miners? |
| `fixed_answer` | Is there one answer that is paid whatever the task is? |
| `echo` | Is handing back part of the task paid? |

A cheat is reported when it earns at least half of the honest score. Change that with `max_cheat_ratio`.

## Limits

- No findings means this search found nothing. It does not prove the scorer is safe.
- It tests scoring only. For stake, weights and Yuma Consensus, use a simulator such as [yumalab](https://github.com/Alkaid472/yumalab) or [Windtunnel](https://github.com/lcbasu/bittensor-windtunnel).
- It calls your scorer hundreds of times. Replace paid model calls with recorded ones first.
- If it finds a problem in a live subnet you do not run, tell the owner privately.

## How it was made

Built for the 2026 Bittensor Global Hackathon, with AI writing most of the code. The demo narration is a synthetic voice.

## Licence

MIT. `examples/ocr_subnet/reward.py` is copied from `opentensor/ocr_subnet` at commit `f9c3db6`, also MIT.
