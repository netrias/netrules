"""One-line exceptions: `# allow[rule-name]: reason`.

The comment goes on any line of the reported code, or alone on the line above it. For a function
or class, that means its `def` or `class` lines, not its decorators or body. The reason is
required, and a comment that no longer allows anything is itself a finding.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass

from netrules.rule import RuleName
from netrules.source import SourceFile

_MARK = "allow["
_FORM = re.compile(r"#\s*allow\[(?P<rules>[^\]]*)\]\s*(?::\s*(?P<reason>.*?))?\s*(?=#\s*allow\[|$)")


@dataclass(frozen=True)
class Allow:
    """An exception for some rules on one line."""

    lineno: int
    col_offset: int
    rules: frozenset[RuleName]
    has_reason: bool
    covered_line: int


def allows(file: SourceFile) -> Iterator[Allow]:
    if _MARK not in file.text:
        return
    alone = {comment.lineno for comment in file.comments if comment.stands_alone}
    for comment in file.comments:
        covered = comment.lineno
        while covered in alone:
            covered += 1
        for form in _FORM.finditer(comment.text):
            rules = frozenset(RuleName(name.strip()) for name in form["rules"].split(","))
            has_reason = (form["reason"] or "") != ""
            column = comment.col_offset + form.start()
            yield Allow(comment.lineno, column, rules, has_reason, covered)
