import ast
from collections.abc import Iterable

from netrules import FileRule, SourceFile

_CLOCKS = ("datetime.datetime.now", "datetime.datetime.utcnow", "time.time", "time.time_ns")


def _check(file: SourceFile) -> Iterable[ast.expr]:
    # Only a second clock reading makes a duration. `now - MAX_AGE` is a point in time, and
    # `now - file_changed_at` must use the wall clock.
    readings = {
        ast.unparse(target)
        for assignment in file.nodes(ast.Assign, ast.AnnAssign)
        if assignment.value is not None and _is_clock(file, assignment.value)
        for target in _targets(assignment)
    }
    for difference in file.nodes(ast.BinOp):
        if not isinstance(difference.op, ast.Sub) or not _is_clock(file, difference.left):
            continue
        if _is_clock(file, difference.right) or ast.unparse(difference.right) in readings:
            yield difference


def _targets(assignment: ast.Assign | ast.AnnAssign) -> list[ast.expr]:
    return assignment.targets if isinstance(assignment, ast.Assign) else [assignment.target]


def _is_clock(file: SourceFile, node: ast.expr) -> bool:
    return isinstance(node, ast.Call) and file.name_of(node.func) in _CLOCKS


RULE = FileRule(
    why="The wall clock can jump, so a duration measured with it can be wrong or negative.",
    instead="Measure with time.monotonic() or time.perf_counter().",
    bad=(
        "import time\n\ndrift = time.time() - time.time()\n",
        "import time\n\nstarted: float = time.time()\nelapsed = time.time() - started\n",
        "import time\n\nstarted = time.time()\nwork()\nelapsed = time.time() - started\n",
    ),
    good=(
        "import time\n\nstarted = time.monotonic()\nwork()\nelapsed = time.monotonic() - started\n",
        "import time\n\nage = time.time() - path.stat().st_mtime\ncutoff = time.time() - MAX_AGE\n",
    ),
    check=_check,
)
