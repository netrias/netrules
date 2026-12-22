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
from netrules.source import Comment, Position, SourceFile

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
    line = comment.lineno
    if comment.stands_alone:
        while line in alone:
            line += 1
        ends = [statement.last for statement in statements if statement.first == line]
        # Starting at the comment lets it cover a finding about the file as a whole, on line 1.
        return _Lines(comment.lineno, max(ends, default=line))
    starts = [statement.first for statement in statements if statement.last == line]
    return _Lines(min(starts, default=line), line)


def _statements(file: SourceFile, alone: frozenset[int]) -> Iterator[_Lines]:
    """Yield the lines of each statement, without its body if it has one."""

    texts = file.text.split("\n")
    for node in ast.walk(file.tree):
        if not isinstance(node, ast.stmt | ast.ExceptHandler):
            continue
        body = _body_start(node)
        if body is None:
            yield _Lines(node.lineno, node.end_lineno or node.lineno)
            continue
        last = body.lineno
        before_body = texts[last - 1].encode()[: body.col_offset]
        if not before_body.strip():
            last -= 1
            while last in alone or not texts[last - 1].strip():
                last -= 1
        yield _Lines(_start(node).lineno, last)


def _body_start(node: ast.stmt | ast.ExceptHandler) -> Position | None:
    match node:
        case ast.Match():
            return Position(node.cases[0].pattern.lineno)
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
            | ast.Try()
            | ast.TryStar()
            | ast.ExceptHandler()
        ):
            return _start(node.body[0])
        case _:
            return None


def _start(node: ast.stmt | ast.ExceptHandler) -> Position:
    """Return where a statement starts: at its first decorator, if it has one."""

    match node:
        case (
            ast.FunctionDef(decorator_list=[first, *_])
            | ast.AsyncFunctionDef(decorator_list=[first, *_])
            | ast.ClassDef(decorator_list=[first, *_])
        ):
            # The decorator's position is after its `@`, which is in the statement's own column.
            return Position(first.lineno, node.col_offset)
        case _:
            return Position(node.lineno, node.col_offset)
