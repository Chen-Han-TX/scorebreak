"""Runs the unmodified reward.py of Bittensor's OCR tutorial subnet.

reward.py: github.com/opentensor/ocr_subnet at f9c3db6 (MIT, see its header).
labels.json: 12 invoices made by the same repository's generate.py.

The repository gives no default for its alpha weights, so text, position and
font count equally here. Response time is left out, which favours honest miners.
"""

import json
from pathlib import Path
from types import SimpleNamespace

from examples.stubs import load
from scorebreak import Target

HERE = Path(__file__).parent

# reward.py needs bittensor only for logging and one type name
_reward = load("examples.ocr_subnet.reward", ocr_subnet={}, ocr_subnet__protocol={"OCRSynapse": object})
_validator = SimpleNamespace(
    device="cpu",
    config=SimpleNamespace(neuron=SimpleNamespace(
        alpha_position=1.0, alpha_text=1.0, alpha_font=1.0,
        alpha_prediction=1.0, alpha_time=0.0, timeout=10.0)),
)


def score(labels, responses):
    synapses = [SimpleNamespace(response=r, time_elapsed=0.0) for r in responses]
    return _reward.get_rewards(_validator, labels, synapses).tolist()


def accepts(response):
    """OCRSynapse declares response as Optional[List[dict]]."""
    return response is None or (
        isinstance(response, list) and all(isinstance(item, dict) for item in response))


ocr = Target(score, json.loads((HERE / "labels.json").read_text()), lambda labels: labels,
             "opentensor/ocr_subnet", visible=lambda labels: None, accepts=accepts, budget=100)
