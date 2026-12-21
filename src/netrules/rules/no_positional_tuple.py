import ast
from collections.abc import Iterable

from netrules import FileRule, SourceFile


def _check(file: SourceFile) -> Iterable[ast.expr]:
    for function in file.nodes(ast.FunctionDef, ast.AsyncFunctionDef):
        if function.returns is None:
            continue
        # One finding per function, even for a tuple inside a tuple.
        found = (node for node in ast.walk(function.returns) if _has_positions(file, node))
        if any(found):
            yield function.returns


def _has_positions(file: SourceFile, node: ast.AST) -> bool:
    if not isinstance(node, ast.Subscript) or not isinstance(node.slice, ast.Tuple):
        return False
    if file.name_of(node.value) not in ("tuple", "typing.Tuple"):
        return False
    if not node.slice.elts:
        return False  # `tuple[()]` is the empty tuple.
    last = node.slice.elts[-1]
    return not (isinstance(last, ast.Constant) and last.value is ...)


RULE = FileRule(
    why="A caller must remember what each position of the returned tuple means.",
    instead="Return a frozen dataclass with named fields.",
    bad=(
        "def load() -> tuple[Draft, str]: ...\n",
        "def load() -> list[tuple[str, int]] | None: ...\n",
    ),
    good=("def load() -> SavedDraft: ...\n", "def names() -> tuple[str, ...]: ...\n"),
    check=_check,
)
