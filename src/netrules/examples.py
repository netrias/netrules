"""Prove each rule with its own examples."""

from collections.abc import Iterator
from pathlib import PurePosixPath

from netrules.load import RuleBook
from netrules.rule import FileRule, Rule
from netrules.source import Project, SourceFile


def wrong_examples(book: RuleBook) -> Iterator[str]:
    """Describe each example whose rule does not find what the example says it finds."""

    for name in sorted(book.names):
        rule = book.rule(name)
        if not rule.bad or not rule.good:
            yield f"{name}: needs at least one bad and one good example"
        for kind, expected, counts in (
            ("bad", 1, _finding_counts(rule, bad=True)),
            ("good", 0, _finding_counts(rule, bad=False)),
        ):
            for number, count in enumerate(counts, start=1):
                if count != expected:
                    yield f"{name}: {kind} example {number} has {count} findings, not {expected}"


def _finding_counts(rule: Rule, bad: bool) -> list[int]:
    if isinstance(rule, FileRule):
        texts = rule.bad if bad else rule.good
        return [len([*rule.check(_file("example.py", text))]) for text in texts]
    projects = rule.bad if bad else rule.good
    return [
        len([*rule.check(Project(tuple(_file(path, text) for path, text in files.items())))])
        for files in projects
    ]


def _file(path: str, text: str) -> SourceFile:
    return SourceFile(PurePosixPath(path), text)
