import re
from collections.abc import Iterable

from netrules import Comment, FileRule, SourceFile

_CODES = r"[A-Z]+[0-9]+(?:[,\s]+[A-Z]+[0-9]+)*"
_SUPPRESSION = re.compile(
    rf"(?:ruff:\s*)?noqa(?:\s*:\s*{_CODES})?"
    rf"|nosec(?:\s+{_CODES})?"
    r"|(?:type|pyright|ty):\s*ignore(?:\[[^\]]*\])?",
    re.IGNORECASE,
)
_WORD = re.compile(r"\w")


def _check(file: SourceFile) -> Iterable[Comment]:
    if _SUPPRESSION.search(file.text) is None:
        return
    explained = {
        comment.lineno + 1
        for comment in file.comments
        if comment.stands_alone and not comment.text.startswith("#!")
    }
    for comment in file.comments:
        text, count = _SUPPRESSION.subn("", comment.text)
        if count and not _WORD.search(text) and comment.lineno not in explained:
            yield comment


RULE = FileRule(
    why="Without a reason, nobody can tell if a silenced warning is still safe to silence.",
    instead="Add the reason after the suppression, or in a comment on the line above.",
    bad=("import app  # noqa: F401\n", "size = item.size  # type: ignore[attr-defined]\n"),
    good=(
        "import app  # noqa: F401 -- registers the plugins\n",
        "# The library ships no types.\nsize = item.size  # type: ignore[attr-defined]\n",
    ),
    check=_check,
)
