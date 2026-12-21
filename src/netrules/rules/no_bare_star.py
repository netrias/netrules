import ast
from collections.abc import Iterable

from netrules import FileRule, SourceFile


def _check(file: SourceFile) -> Iterable[ast.stmt]:
    for function in file.nodes(ast.FunctionDef, ast.AsyncFunctionDef):
        if function.args.kwonlyargs and not function.args.vararg:
            yield function


RULE = FileRule(
    why="A keyword-only marker adds call-site ceremony and often covers for too many parameters.",
    instead="Remove the `*`. If the call is then unclear, use a domain type or fewer parameters.",
    bad=("def save(run, *, overwrite): ...\n",),
    good=("def save(run: Run, overwrite: bool) -> None: ...\n",),
    check=_check,
)
