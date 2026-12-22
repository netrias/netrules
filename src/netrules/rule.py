"""What a rule is."""

import ast
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import NewType

from netrules.source import Located, Project, SourceFile

# The rule's file name without `.py`, with hyphens: `no_cast.py` holds `no-cast`.
RuleName = NewType("RuleName", str)


@dataclass(frozen=True)
class FileRule:
    """A rule that needs one file at a time. Most rules are this kind."""

    why: str
    instead: str
    # Each bad example is one file with exactly one finding. Each good example has none.
    bad: tuple[str, ...]
    good: tuple[str, ...]
    check: Callable[[SourceFile], Iterable[Located]]


@dataclass(frozen=True)
class Place:
    """A finding of a project rule."""

    file: SourceFile
    at: Located


@dataclass(frozen=True)
class ProjectRule:
    """A rule that compares files. Each example maps file paths to their text."""

    why: str
    instead: str
    bad: tuple[Mapping[str, str], ...]
    good: tuple[Mapping[str, str], ...]
    check: Callable[[Project], Iterable[Place]]


Rule = FileRule | ProjectRule


# allow[no-varargs]: a rule file reads best with a plain list of names
def uses(*names: str) -> Callable[[SourceFile], Iterable[ast.expr]]:
    """Make a check that reports each use of these full names, such as `typing.cast`."""

    def check(file: SourceFile) -> Iterable[ast.expr]:
        for name in names:
            yield from file.references.get(name, ())

    return check
