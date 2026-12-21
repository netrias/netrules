import ast
from collections.abc import Iterable

from netrules import FileRule, SourceFile
from netrules.rules._dataclasses import is_dataclass, is_frozen


def _check(file: SourceFile) -> Iterable[ast.stmt]:
    for kind in file.nodes(ast.ClassDef):
        if is_dataclass(file, kind) and not is_frozen(file, kind):
            yield kind


_IMPORT = "from dataclasses import dataclass\n\n\n"

RULE = FileRule(
    why="A value that can change after it was checked cannot be trusted later.",
    instead="Use @dataclass(frozen=True), and make a new value with dataclasses.replace.",
    bad=(
        _IMPORT + "@dataclass\nclass Run:\n    name: str\n",
        _IMPORT + "@dataclass(slots=True)\nclass Run:\n    name: str\n",
    ),
    good=(_IMPORT + "@dataclass(frozen=True)\nclass Run:\n    name: str\n",),
    check=_check,
)
