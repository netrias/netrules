"""One-line exceptions: `# allow[rule-name]: reason`.

The comment goes at the end of the reported line, or alone on the line above it. The
reason is required, and a comment that no longer allows anything is itself a finding.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass

from netrules.rule import RuleName
from netrules.source import SourceFile

_MARK = "allow["
_FORM = re.compile(r"#\s*allow\[(?P<rules>[^\]]*)\]\s*(?::\s*(?P<reason>.*))?")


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
        form = _FORM.match(comment.text)
        if form is None:
            continue
        covered = comment.lineno
        while covered in alone:
            covered += 1
        names = (name.strip() for name in form["rules"].split(","))
        rules = frozenset(RuleName(name) for name in names)
        reason = form["reason"] or ""
        yield Allow(comment.lineno, comment.col_offset, rules, reason.strip() != "", covered)
