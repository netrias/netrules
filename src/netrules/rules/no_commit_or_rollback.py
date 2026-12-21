import ast
from collections.abc import Iterable

from netrules import FileRule, SourceFile


def _check(file: SourceFile) -> Iterable[ast.expr]:
    for call in file.nodes(ast.Call):
        if isinstance(call.func, ast.Attribute) and call.func.attr in ("commit", "rollback"):
            yield call


RULE = FileRule(
    why="When many places end a transaction, a failure can leave half of a change saved.",
    instead="Let the one place that owns the transaction commit it or roll it back.",
    bad=("connection.commit()\n", "session.rollback()\n"),
    good=("with transaction(database) as connection:\n    save(connection, run)\n",),
    check=_check,
)
