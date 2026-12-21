"""The `netrules` command."""

import argparse
import sys
import traceback
from collections.abc import Mapping
from pathlib import Path

from netrules.config import Config, Level, read_config
from netrules.examples import wrong_examples
from netrules.load import SetupError
from netrules.rule import RuleName
from netrules.run import check_project

_CLEAN = 0
_FOUND = 1
_UNUSABLE = 2


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="netrules", description="Check a project against its own engineering rules."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="check the project in the current directory")
    commands.add_parser("test", help="prove every rule with its own examples")
    explain = commands.add_parser("explain", help="show a rule, or list all rules")
    explain.add_argument("rule", nargs="?")
    options = vars(parser.parse_args())
    try:
        config = read_config(Path.cwd())
        if options["command"] == "check":
            return _check(config)
        if options["command"] == "test":
            return _test(config)
        return _explain(config, options["rule"])
    except SetupError as error:
        print(f"netrules: {error}", file=sys.stderr)
        return _UNUSABLE
    except Exception:
        # A crash must not look like findings. Rule authors need the traceback.
        traceback.print_exc()
        return _UNUSABLE


def _check(config: Config) -> int:
    report = check_project(config)
    for found in report.findings:
        note = " (review)" if found.level is Level.REVIEW else ""
        print(f"{found.path}:{found.line}:{found.column} {found.rule}{note}: {found.message}")
    failures = sum(found.level is Level.FAIL for found in report.findings)
    reviews = len(report.findings) - failures
    print(f"{report.file_count} files checked: {failures} to fix, {reviews} to review.")
    if report.findings:
        print("Run `netrules explain <rule>` for the reason and examples.")
    return _FOUND if failures else _CLEAN


def _test(config: Config) -> int:
    problems = [*wrong_examples(config.book)]
    for problem in problems:
        print(problem)
    print(f"{len(config.book.names)} rules tested: {len(problems)} problems.")
    return _FOUND if problems else _CLEAN


def _explain(config: Config, wanted: str | None) -> int:
    if wanted is None:
        for name in sorted(config.book.names):
            print(f"{name}: {config.book.rule(name).why}")
        return _CLEAN
    name = RuleName(wanted)
    if name not in config.book.names:
        raise SetupError(f"unknown rule: {name}")
    rule = config.book.rule(name)
    print(f"{name}\n\nWhy: {rule.why}\nInstead: {rule.instead}")
    for title, examples in (("Bad", rule.bad), ("Good", rule.good)):
        for example in examples:
            print(f"\n{title}:\n{_indented(example)}")
    return _CLEAN


def _indented(example: str | Mapping[str, str]) -> str:
    if isinstance(example, str):
        return "\n".join(f"    {line}" for line in example.splitlines())
    return "\n".join(f"    # {path}\n{_indented(text)}" for path, text in example.items())


if __name__ == "__main__":
    sys.exit(main())
