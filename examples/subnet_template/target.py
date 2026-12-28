"""Runs the unmodified reward.py of the official Bittensor subnet template.

reward.py: github.com/RaoFoundation/bittensor-subnet-template at 539b77c (MIT, see its header).
Miners are sent a number and must return its double.
"""

from examples.stubs import load
from scorebreak import Target

_reward = load("examples.subnet_template.reward")


def score(query, responses):
    return _reward.get_rewards(None, query, responses)


def accepts(response):
    """The synapse declares its output as Optional[int]."""
    return response is None or type(response) is int


template = Target(score, [3, 8, 21, 40, 77, 150], lambda query: query * 2,
                  "bittensor-subnet-template", accepts=accepts)
