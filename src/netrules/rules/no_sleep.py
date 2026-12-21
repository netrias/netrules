import ast
from collections.abc import Iterable

from netrules import FileRule, SourceFile, uses, walk_scope

_sleeps = uses("asyncio.sleep", "time.sleep")


def _check(file: SourceFile) -> Iterable[ast.expr]:
    # A short sleep in a loop waits for a condition, which is the fix, not the problem.
    loops = file.nodes(ast.While, ast.For, ast.AsyncFor)
    polling = {id(node) for loop in loops for node in walk_scope(loop)}
    for sleep in _sleeps(file):
        if id(sleep) not in polling:
            yield sleep


RULE = FileRule(
    why="A fixed wait is slow when it is too long, and flaky when it is too short.",
    instead="Wait for the condition itself, in a loop with a limit.",
    bad=("import time\n\nserver.start()\ntime.sleep(1)\n",),
    good=(
        "import time\n\nwhile not server.ready():\n"
        "    assert time.monotonic() < deadline\n    time.sleep(0.01)\n",
        "import time\n\nfor _ in range(50):\n    if server.ready():\n        break\n"
        "    time.sleep(0.01)\n",
    ),
    check=_check,
)
