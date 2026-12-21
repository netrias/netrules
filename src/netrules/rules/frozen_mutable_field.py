import ast
from collections.abc import Iterable, Iterator

from netrules import FileRule, SourceFile

_MUTABLE = frozenset(
    {"bytearray", "dict", "list", "set", "typing.Dict", "typing.List", "typing.Set"}
    | {f"collections.{name}" for name in ("Counter", "OrderedDict", "defaultdict", "deque")}
)


def _check(file: SourceFile) -> Iterable[ast.stmt]:
    for kind in file.nodes(ast.ClassDef):
        if not any(_freezes(file, decorator) for decorator in kind.decorator_list):
            continue
        for field in kind.body:
            if isinstance(field, ast.AnnAssign) and _is_mutable(file, field.annotation):
                yield field


def _freezes(file: SourceFile, decorator: ast.expr) -> bool:
    if not isinstance(decorator, ast.Call):
        return False
    return file.name_of(decorator.func) == "dataclasses.dataclass" and any(
        option.arg == "frozen"
        and isinstance(option.value, ast.Constant)
        and option.value.value is True
        for option in decorator.keywords
    )


def _is_mutable(file: SourceFile, annotation: ast.expr) -> bool:
    return any(
        file.name_of(part.value if isinstance(part, ast.Subscript) else part) in _MUTABLE
        for part in _union_members(annotation)
    )


def _union_members(annotation: ast.expr) -> Iterator[ast.expr]:
    if isinstance(annotation, ast.BinOp):
        yield from _union_members(annotation.left)
        yield from _union_members(annotation.right)
    else:
        yield annotation


_HEADER = "from dataclasses import dataclass\n\n\n@dataclass(frozen=True)\nclass Run:\n"

RULE = FileRule(
    why="A frozen dataclass does not freeze the list, dict, or set inside it.",
    instead="Use tuple, frozenset, or Mapping.",
    bad=(_HEADER + "    steps: list[str]\n", _HEADER + "    outputs: dict[str, str] | None\n"),
    good=(_HEADER + "    steps: tuple[str, ...]\n    outputs: Mapping[str, str]\n",),
    check=_check,
)
