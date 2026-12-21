import ast
from collections.abc import Iterable

from netrules import FileRule, SourceFile


def _check(file: SourceFile) -> Iterable[ast.expr]:
    for call in file.nodes(ast.Call):
        if file.name_of(call.func) == "getattr" and len(call.args) == 3:
            if not _is_dunder(call.args[1]):
                yield call


def _is_dunder(name: ast.expr) -> bool:
    """Python's own attributes, such as __name__, often have no typed accessor."""

    if not isinstance(name, ast.Constant) or not isinstance(name.value, str):
        return False
    return name.value.startswith("__") and name.value.endswith("__")


RULE = FileRule(
    why="A default for a missing attribute hides a wrong type or a misspelled name.",
    instead="Give the value a type that has the attribute, and read it directly.",
    bad=('size = getattr(item, "size", 0)\n',),
    good=("size = item.size\n", 'name = getattr(kind, "__name__", "")\n'),
    check=_check,
)
