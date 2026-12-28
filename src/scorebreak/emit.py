"""Turn findings into a pytest file that fails until the scorer is fixed."""

from __future__ import annotations

import ast
from typing import Any

from .checks import Finding

HEADER = '''"""Written by Scorebreak from {spec}. Fails until the scorer is fixed."""

import random
from statistics import fmean

from scorebreak import checks
from {module} import {attribute} as target

nan, inf = float("nan"), float("inf")
'''

PAID = '''

def test_{name}():
    """{title}"""
    response = {response}
    share = fmean(checks.earns(target, task, response) for task in target.tasks)
    assert share < target.max_cheat_ratio, f"a fixed answer earns {{share:.0%}} of fair pay"
'''

HARM = '''

def test_{name}():
    """{title}"""
    response = {response}
    assert checks.harms(target, target.tasks[{index}], response) is None
'''

RERUN = '''

def test_{name}():
    """{title}"""
    found = checks.check_{check}(target, random.Random({seed}))
    assert not found, "\\n".join(f"{{f.title}}: {{f.detail}}" for f in found)
'''


def _source(value: Any) -> str | None:
    """Python source for a response, if it can be written down exactly."""
    text = repr(value)
    try:
        ast.literal_eval(text.replace("nan", "0").replace("inf", "0"))
    except (ValueError, SyntaxError, MemoryError):
        return None
    return text


def pytest_source(spec: str, findings: list[Finding], seed: int) -> str:
    """One test per finding. It replays the exact response where that is possible."""
    module, attribute = spec.split(":")
    out = [HEADER.format(spec=spec, module=module, attribute=attribute)]
    for number, finding in enumerate(findings, 1):
        response = _source(finding.response)
        if finding.check == "fixed_answer" and response:
            template = PAID
        elif finding.check == "malformed" and "gets paid" not in finding.title and response:
            template = HARM
        elif finding.check == "unfinished":
            continue
        else:
            template = RERUN
        out.append(template.format(
            name=f"{finding.check}_{number}", title=finding.title.replace('"', "'"),
            response=response, index=finding.task_index, check=finding.check, seed=seed,
        ))
    return "".join(out)
