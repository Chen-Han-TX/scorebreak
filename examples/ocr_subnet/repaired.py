"""The same reward.py, repaired one step at a time. Run Scorebreak on each step."""

from dataclasses import replace

from scorebreak import isolate, pay_above_replay

from .target import ocr

_invoices = list(ocr.tasks)


def _charge_for_extra_sections(labels, responses):
    """Sending twice as many sections as the invoice has halves the score."""
    counts = [len(r) if r else 0 for r in responses]
    return [s * len(labels) / max(len(labels), n) for s, n in zip(ocr.score(labels, responses), counts)]


def _other_invoices(labels):
    """A real validator would keep the last few invoices it sent out."""
    return [other for other in _invoices if other != labels]


step1 = replace(ocr, name="step 1: isolate bad responses", score=isolate(ocr.score))
step2 = replace(ocr, name="step 2: and charge for extra sections",
                score=isolate(_charge_for_extra_sections))
step3 = replace(ocr, name="step 3: and pay only above replayed answers",
                score=pay_above_replay(step2.score, _other_invoices))
