import ast
from collections.abc import Iterable

from netrules import FileRule, SourceFile, walk_scope


def _check(file: SourceFile) -> Iterable[ast.ExceptHandler]:
    # A handler inside two loops is found twice; the dict keeps it once.
    found = {
        id(node): node
        for loop in file.nodes(ast.For, ast.AsyncFor, ast.While)
        for node in walk_scope(loop)
        if isinstance(node, ast.ExceptHandler) and _catches_all(file, node) and _is_silent(node)
    }
    return found.values()


def _catches_all(file: SourceFile, handler: ast.ExceptHandler) -> bool:
    if handler.type is None:
        return True
    kinds = handler.type.elts if isinstance(handler.type, ast.Tuple) else [handler.type]
    return any(file.name_of(kind) in ("BaseException", "Exception") for kind in kinds)


def _is_silent(handler: ast.ExceptHandler) -> bool:
    return all(
        isinstance(statement, ast.Pass | ast.Continue)
        or (isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Constant))
        for statement in handler.body
    )


RULE = FileRule(
    why="The loop looks successful while items are lost, and nothing says which or why.",
    instead="Catch the specific error, and record or return each failed item.",
    bad=(
        "for run in runs:\n    try:\n        save(run)\n    except Exception:\n        continue\n",
    ),
    good=(
        "for run in runs:\n    try:\n        save(run)\n"
        "    except StorageError as error:\n        failed.append(error)\n",
        "for run in runs:\n    try:\n        load(run)\n"
        "    except NotSavedYet:\n        continue\n",
    ),
    check=_check,
)
