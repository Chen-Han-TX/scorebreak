"""Attack a scoring function. Exits 0 if nothing got through, 1 if something did, 2 if unfinished."""

from __future__ import annotations

import argparse
import importlib
import json
import sys
from dataclasses import replace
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


def markdown(target: Target, findings: list[Finding]) -> str:
    """The same report for a pull request or a CI summary."""
    if not findings:
        return f"### Scorebreak: {target.name}\n\nNothing got through."
    lines = [f"### Scorebreak: {target.name}", "", "| Check | Problem |", "|---|---|"]
    lines += [f"| {f.check} | {f.title} |" for f in findings]
    for f in findings:
        lines += ["", f"**{f.title}**", "", "```text", f.detail, "```"]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="scorebreak", description=__doc__)
    parser.add_argument("target", help="module:attribute of a scorebreak.Target")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--budget", type=int, help="how many answers the search tries")
    parser.add_argument("--seconds", type=float, help="when the search gives up")
    parser.add_argument("--json", action="store_true", help="print findings as JSON")
    parser.add_argument("--markdown", type=Path, metavar="FILE", help="add a Markdown report to a file")
    parser.add_argument("--write-test", type=Path, metavar="FILE", help="save a failing pytest file")
    args = parser.parse_args(argv)

    target = load(args.target)
    limits = {"budget": args.budget, "seconds": args.seconds}
    target = replace(target, **{k: v for k, v in limits.items() if v is not None})
    findings = run(target, args.seed)
    if args.json:
        print(json.dumps([finding.as_dict() for finding in findings], indent=2))
    else:
        print(show(target, findings))
    if args.markdown:
        with args.markdown.open("a") as report:
            report.write(markdown(target, findings) + "\n")
    if args.write_test and findings:
        args.write_test.write_text(pytest_source(args.target, findings, args.seed))
    if any(finding.check != "unfinished" for finding in findings):
        return 1
    return 2 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
