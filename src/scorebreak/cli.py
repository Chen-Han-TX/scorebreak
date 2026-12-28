"""scorebreak path.to.module:target"""

from __future__ import annotations

import argparse
import importlib
import json
import sys
from pathlib import Path

from .checks import Finding, run
from .emit import pytest_source
from .target import Target


def load(spec: str) -> Target:
    module, _, attribute = spec.partition(":")
    if not attribute:
        raise SystemExit("Name the target as module:attribute, for example examples.leaky:overlap")
    sys.path.insert(0, str(Path.cwd()))
    found = getattr(importlib.import_module(module), attribute)
    if not isinstance(found, Target):
        raise SystemExit(f"{spec} is a {type(found).__name__}, not a scorebreak.Target")
    return found


def show(target: Target, findings: list[Finding]) -> str:
    if not findings:
        return f"{target.name}: nothing got through"
    lines = [f"{target.name}: {len(findings)} problem{'s' * (len(findings) > 1)}"]
    for finding in findings:
        lines += ["", f"  [{finding.check}] {finding.title}", *(f"    {line}" for line in finding.detail.split("\n"))]
        if finding.check in ("fixed_answer", "echo"):
            text = repr(finding.response)
            lines.append(f"    response: {text if len(text) <= 160 else text[:157] + '...'}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="scorebreak", description=__doc__)
    parser.add_argument("target", help="module:attribute of a scorebreak.Target")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--json", action="store_true", help="print findings as JSON")
    parser.add_argument("--write-test", type=Path, metavar="FILE", help="save a failing pytest file")
    args = parser.parse_args(argv)

    target = load(args.target)
    findings = run(target, args.seed)
    if args.json:
        print(json.dumps([finding.as_dict() for finding in findings], indent=2))
    else:
        print(show(target, findings))
    if args.write_test and findings:
        args.write_test.write_text(pytest_source(args.target, findings, args.seed))
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
