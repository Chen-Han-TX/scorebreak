"""Small scorers with mistakes that are easy to make. Written for this demo."""

import math

from scorebreak import Target, per_response

QUESTIONS = [
    {"question": "what is the capital of france", "answer": "the capital of france is paris"},
    {"question": "who wrote the tempest", "answer": "the tempest is a play by william shakespeare"},
    {"question": "what is the largest planet", "answer": "jupiter is the largest of the planets"},
    {"question": "where is the eiffel tower", "answer": "the eiffel tower is in the city of paris"},
    {"question": "what is water made of", "answer": "water is made of hydrogen and oxygen"},
    {"question": "who painted the mona lisa", "answer": "the mona lisa is a work of leonardo"},
]


def _overlap(task, response):
    """Counts shared words, but never charges for extra ones."""
    reference = set(task["answer"].split())
    return len(reference & set(response.split())) / len(reference)


def _question(task):
    """Miners are sent the question, not the answer."""
    return {"question": task["question"]}


overlap = Target(per_response(_overlap), QUESTIONS, lambda t: t["answer"], "word overlap", _question)


def _long_answers(task, response):
    """Takes a long answer as a sign of effort."""
    return min(1.0, len(response.split()) / 8)


length = Target(per_response(_long_answers), QUESTIONS, lambda t: t["answer"], "answer length",
                _question, accepts=lambda r: isinstance(r, str))

PRICES = [{"last": p, "next": p * m} for p, m in
          [(100.0, 1.01), (52.0, 0.99), (8.0, 1.02), (410.0, 1.004), (77.0, 0.98), (23.0, 1.015)]]


def _last_price(task):
    return {"last": task["last"]}


def _relative_error(task, responses):
    """Ranks miners against the worst error in the round."""
    errors = [abs(r - task["next"]) for r in responses]
    worst = max(errors) or 1.0
    return [1.0 - e / worst if worst else 1.0 for e in errors]


forecast = Target(_relative_error, PRICES, lambda t: t["next"], "relative forecast error", _last_price)


def _fixed_scale(task, response):
    """Ignores anything that is not a finite number and scores on a fixed scale."""
    if isinstance(response, bool) or not isinstance(response, (int, float)):
        return 0.0
    try:
        value = float(response)
    except OverflowError:
        return 0.0
    if not math.isfinite(value):
        return 0.0
    baseline = abs(task["last"] - task["next"])
    return max(0.0, 1.0 - abs(value - task["next"]) / baseline)


sound = Target(per_response(_fixed_scale), PRICES, lambda t: t["next"], "error against last price",
               _last_price)
