import ast
from collections.abc import Iterable, Iterator

from netrules import FileRule, SourceFile
from netrules.rules._dataclasses import is_frozen

_MUTABLE = frozenset(
    {"bytearray", "dict", "list", "set", "typing.Dict", "typing.List", "typing.Set"}
    | {f"collections.abc.Mutable{name}" for name in ("Mapping", "Sequence", "Set")}
    | {f"collections.{name}" for name in ("Counter", "OrderedDict", "defaultdict", "deque")}
)
_WRAPPERS = ("typing.Annotated", "typing.Optional", "typing.Union")


def _check(file: SourceFile) -> Iterable[ast.stmt]:
    for kind in file.nodes(ast.ClassDef):
        if not is_frozen(file, kind):
            continue
        for field in kind.body:
            if isinstance(field, ast.AnnAssign) and _is_mutable(file, field.annotation):
                yield field


def _is_mutable(file: SourceFile, annotation: ast.expr) -> bool:
    return any(
        file.name_of(part.value if isinstance(part, ast.Subscript) else part) in _MUTABLE
        for part in _parts(file, annotation)
    )


def _parts(file: SourceFile, annotation: ast.expr) -> Iterator[ast.expr]:
    """Yield each type of a union, and the type inside Optional or Annotated."""

    match annotation:
        case ast.BinOp(left=left, right=right):
            inner = [left, right]
        case ast.Subscript(value=wrapper, slice=content) if file.name_of(wrapper) in _WRAPPERS:
            inner = content.elts if isinstance(content, ast.Tuple) else [content]
        case _:
            yield annotation
            return
    for part in inner:
        yield from _parts(file, part)


_HEADER = "from dataclasses import dataclass\n\n\n@dataclass(frozen=True)\nclass Run:\n"

RULE = FileRule(
    why="A frozen dataclass does not freeze the list, dict, or set inside it.",
    instead="Use tuple, frozenset, or Mapping.",
    bad=(
        _HEADER + "    steps: list[str]\n",
        _HEADER + "    outputs: dict[str, str] | None\n",
        "from typing import Optional\n" + _HEADER + "    steps: Optional[list[str]]\n",
    ),
    good=(_HEADER + "    steps: tuple[str, ...]\n    outputs: Mapping[str, str]\n",),
    check=_check,
)
