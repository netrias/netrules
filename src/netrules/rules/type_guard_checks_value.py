import ast
from collections.abc import Iterable

from netrules import FileRule, SourceFile

_GUARDS = tuple(
    f"{module}.{name}"
    for module in ("typing", "typing_extensions")
    for name in ("TypeGuard", "TypeIs")
)
# Calls that say nothing about a value's type.
_WEAK_CALLS = ("bool", "getattr", "hasattr", "len", "typing.cast")


def _check(file: SourceFile) -> Iterable[ast.stmt]:
    for function in file.nodes(ast.FunctionDef, ast.AsyncFunctionDef):
        if _is_guard(file, function.returns) and not _checks_something(file, function):
            yield function


def _is_guard(file: SourceFile, returns: ast.expr | None) -> bool:
    return isinstance(returns, ast.Subscript) and file.name_of(returns.value) in _GUARDS


def _checks_something(file: SourceFile, function: ast.AST) -> bool:
    return any(
        isinstance(node, ast.Compare | ast.Match)
        or (isinstance(node, ast.Call) and file.name_of(node.func) not in _WEAK_CALLS)
        for node in ast.walk(function)
    )


RULE = FileRule(
    why="The type checker believes a type guard, so a guard that checks nothing is a hidden cast.",
    instead="Check the value with isinstance, or parse it into a new type.",
    bad=(
        "from typing import TypeGuard\n\n\n"
        "def is_run(value: object) -> TypeGuard[Run]:\n    return bool(value)\n",
    ),
    good=(
        "from typing import TypeGuard\n\n\n"
        "def is_run(value: object) -> TypeGuard[Run]:\n    return isinstance(value, Run)\n",
    ),
    check=_check,
)
