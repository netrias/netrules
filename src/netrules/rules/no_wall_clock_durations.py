import ast
from collections.abc import Iterable

from netrules import FileRule, SourceFile

_CLOCKS = ("datetime.datetime.now", "datetime.datetime.utcnow", "time.time", "time.time_ns")


def _check(file: SourceFile) -> Iterable[ast.expr]:
    for difference in file.nodes(ast.BinOp):
        if not isinstance(difference.op, ast.Sub) or not _is_clock(file, difference.left):
            continue
        # `now - 3600` and `now - timedelta(days=1)` are points in time, not durations.
        if not _is_fixed_amount(file, difference.right):
            yield difference


def _is_clock(file: SourceFile, node: ast.expr) -> bool:
    return isinstance(node, ast.Call) and file.name_of(node.func) in _CLOCKS


def _is_fixed_amount(file: SourceFile, node: ast.expr) -> bool:
    if isinstance(node, ast.Call):
        return file.name_of(node.func) == "datetime.timedelta"
    return isinstance(node, ast.Constant)


RULE = FileRule(
    why="The wall clock can jump, so a duration measured with it can be wrong or negative.",
    instead="Measure with time.monotonic() or time.perf_counter().",
    bad=("import time\n\nelapsed = time.time() - started\n",),
    good=(
        "import time\n\nelapsed = time.monotonic() - started\n",
        "from datetime import datetime, timedelta\n\n"
        "yesterday = datetime.now(tz=UTC) - timedelta(days=1)\n",
    ),
    check=_check,
)
