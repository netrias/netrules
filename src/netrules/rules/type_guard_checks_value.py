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
        if not _is_guard(file, function.returns) or _is_stub(function):
            continue
        if not _checks_something(file, function):
            yield function


def _is_stub(function: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    """An overload or a Protocol method has only `...`, maybe after a docstring."""

    last = function.body[-1]
    return (
        isinstance(last, ast.Expr)
        and isinstance(last.value, ast.Constant)
        and last.value.value is ...
    )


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
        "from typing import Protocol, TypeGuard\n\n\nclass Checker(Protocol):\n"
        "    def is_run(self, value: object) -> TypeGuard[Run]: ...\n",
    ),
    check=_check,
)
