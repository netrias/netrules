import ast
from collections.abc import Iterable

from netrules import FileRule, SourceFile, uses, walk_scope

_sleeps = uses("asyncio.sleep", "time.sleep")


def _check(file: SourceFile) -> Iterable[ast.expr]:
    # A short sleep in a `while` loop waits for a condition, which is the fix, not the problem.
    polling = {id(node) for loop in file.nodes(ast.While) for node in walk_scope(loop)}
    for sleep in _sleeps(file):
        if id(sleep) not in polling:
            yield sleep


RULE = FileRule(
    why="A fixed wait is slow when it is too long, and flaky when it is too short.",
    instead="Wait for the condition itself, in a `while` loop with a deadline.",
    bad=("import time\n\nserver.start()\ntime.sleep(1)\n",),
    good=(
        "import time\n\nwhile not server.ready():\n"
        "    assert time.monotonic() < deadline\n    time.sleep(0.01)\n",
    ),
    check=_check,
)
