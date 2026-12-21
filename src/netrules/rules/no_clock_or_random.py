import ast
from collections.abc import Iterable

from netrules import FileRule, SourceFile, uses

_named_uses = uses(
    "datetime.date.today",
    "datetime.datetime.now",
    "datetime.datetime.today",
    "datetime.datetime.utcnow",
    "os.urandom",
    "time.monotonic",
    "time.monotonic_ns",
    "time.perf_counter",
    "time.perf_counter_ns",
    "time.time",
    "time.time_ns",
    "uuid.uuid1",
    "uuid.uuid4",
)


def _check(file: SourceFile) -> Iterable[ast.expr]:
    yield from _named_uses(file)
    for name, found in file.references.items():
        module, _, function = name.partition(".")
        if module in ("random", "secrets") and function and "." not in function:
            yield from found


RULE = FileRule(
    why="Code that reads the clock or makes random values gives a different result on each run.",
    instead="Take the time or the new ID as a parameter, and let the outer layer make it.",
    bad=(
        "from datetime import UTC, datetime\n\nfinished_at = datetime.now(UTC)\n",
        "import uuid\n\nrun_id = uuid.uuid4()\n",
        "import random\n\nchosen = random.choice(runs)\n",
    ),
    good=(
        "from datetime import datetime\n\n\n"
        "def finish(run: Run, at: datetime) -> FinishedRun:\n    return FinishedRun(run, at)\n",
    ),
    check=_check,
)
