"""One-line exceptions: `# allow[rule-name]: reason`.

A comment at the end of a statement, or alone above it, covers that statement. For a statement
with a body, such as a function or an `if`, it covers the lines before the body. Formatters move
a comment to the end of the statement, so this keeps an exception working when a line is wrapped.
A comment anywhere else covers one line.

The reason is required, and a comment that no longer allows anything is itself a finding.
"""

import ast
import re
from collections.abc import Iterator
from dataclasses import dataclass

from netrules.rule import RuleName
from netrules.source import Comment, SourceFile

_FORM = re.compile(r"#\s*allow\[(?P<rules>[^\]]*)\](?:\s*:\s*(?P<reason>.*?)\s*(?=#\s*allow\[|$))?")


@dataclass(frozen=True)
class _Lines:
    """A range of line numbers, with both ends included."""

    first: int
    last: int


@dataclass(frozen=True)
class Allow:
    """An exception for some rules on some lines."""

    lineno: int
    col_offset: int
    rules: frozenset[RuleName]
    has_reason: bool
    lines: _Lines

    def covers(self, line: int) -> bool:
        return self.lines.first <= line <= self.lines.last


def allows(file: SourceFile) -> Iterator[Allow]:
    if "allow[" not in file.text:
        return
    marked = [comment for comment in file.comments if _FORM.search(comment.text)]
    if not marked:
        return
    alone = frozenset(comment.lineno for comment in file.comments if comment.stands_alone)
    statements = [*_statements(file, alone)]
    for comment in marked:
        lines = _covered_lines(comment, alone, statements)
        for form in _FORM.finditer(comment.text):
            rules = frozenset(RuleName(name.strip()) for name in form["rules"].split(","))
            column = comment.col_offset + form.start()
            yield Allow(comment.lineno, column, rules, bool(form["reason"]), lines)


def _covered_lines(comment: Comment, alone: frozenset[int], statements: list[_Lines]) -> _Lines:
    if comment.stands_alone:
        line = comment.lineno
        while line in alone:
            line += 1
        matches = [statement for statement in statements if statement.first == line]
    else:
        line = comment.lineno
        matches = [statement for statement in statements if statement.last == line]
    # Several statements can share a line, as in `if ready: start()`. Take the shortest.
    return min(matches, key=lambda found: found.last - found.first, default=_Lines(line, line))


def _statements(file: SourceFile, alone: frozenset[int]) -> Iterator[_Lines]:
    """Yield the lines of each statement, without its body if it has one."""

    texts = file.text.split("\n")
    for node in ast.walk(file.tree):
        if not isinstance(node, ast.stmt | ast.ExceptHandler):
            continue
        first = _first_line(node)
        match node:
            case (
                ast.FunctionDef()
                | ast.AsyncFunctionDef()
                | ast.ClassDef()
                | ast.If()
                | ast.For()
                | ast.AsyncFor()
                | ast.While()
                | ast.With()
                | ast.AsyncWith()
                | ast.ExceptHandler()
            ):
                last = max(node.lineno, _first_line(node.body[0]) - 1)
                while last > node.lineno and (last in alone or not texts[last - 1].strip()):
                    last -= 1
            case _:
                last = node.end_lineno or node.lineno
        yield _Lines(first, last)


def _first_line(node: ast.stmt | ast.ExceptHandler) -> int:
    """Return the first line of a statement, which is above `lineno` if it has decorators."""

    match node:
        case ast.FunctionDef() | ast.AsyncFunctionDef() | ast.ClassDef():
            return min([node.lineno, *(decorator.lineno for decorator in node.decorator_list)])
        case _:
            return node.lineno
