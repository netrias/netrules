import ast
from collections.abc import Iterable

from netrules import FileRule, SourceFile

_CHANGING_CALLS = frozenset(
    {"os.putenv", "os.unsetenv"}
    | {f"os.environ.{name}" for name in ("clear", "pop", "popitem", "setdefault", "update")}
)


def _check(file: SourceFile) -> Iterable[ast.expr]:
    for target in file.nodes(ast.Attribute, ast.Subscript):
        changed = target.value if isinstance(target, ast.Subscript) else target
        if not isinstance(target.ctx, ast.Load) and file.name_of(changed) == "os.environ":
            yield target
    for call in file.nodes(ast.Call):
        if file.name_of(call.func) in _CHANGING_CALLS:
            yield call


RULE = FileRule(
    why="A changed environment variable stays changed for every later test in the process.",
    instead="Use monkeypatch.setenv or monkeypatch.delenv, which undo the change.",
    bad=(
        'import os\n\nos.environ["MODE"] = "test"\n',
        'import os\n\nos.environ.pop("MODE", None)\n',
        'import os\n\nos.environ |= {"MODE": "test"}\n',
    ),
    good=(
        'def test_mode(monkeypatch) -> None:\n    monkeypatch.setenv("MODE", "test")\n',
        'import os\n\nmode = os.environ["MODE"]\n',
    ),
    check=_check,
)
