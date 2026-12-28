"""Turn findings into a pytest file that fails until the scorer is fixed."""

from __future__ import annotations

from .checks import Finding

HEADER = '''"""Written by Scorebreak from {spec}. Fails until the scorer is fixed."""

import random

import pytest

from scorebreak import checks
from {module} import {attribute} as target


@pytest.mark.parametrize("check", {names})
def test_scorer(check):
    findings = getattr(checks, f"check_{{check}}")(target, random.Random({seed}))
    assert not findings, "\\n".join(f"{{f.title}}: {{f.detail}}" for f in findings)
'''


def pytest_source(spec: str, findings: list[Finding], seed: int) -> str:
    module, attribute = spec.split(":")
    names = sorted({finding.check for finding in findings})
    return HEADER.format(spec=spec, module=module, attribute=attribute, names=names, seed=seed)
