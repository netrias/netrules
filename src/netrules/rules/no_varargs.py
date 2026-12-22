import ast
from collections.abc import Iterable

from netrules import FileRule, SourceFile


def _check(file: SourceFile) -> Iterable[ast.stmt]:
    for function in file.nodes(ast.FunctionDef, ast.AsyncFunctionDef):
        if function.args.vararg or function.args.kwarg:
            yield function


RULE = FileRule(
    why="*args and **kwargs hide what a function accepts from readers and the type checker.",
    instead="Name each parameter, or take one typed collection.",
    bad=("def save(*rows): ...\n", "async def save(**options): ...\n"),
    good=("def save(rows: list[Row], overwrite: bool) -> None: ...\n",),
    check=_check,
)
