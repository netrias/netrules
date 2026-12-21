import ast
from collections.abc import Iterable

from netrules import FileRule, SourceFile, uses

_changing_uses = uses("os.chdir", "sys.path.append", "sys.path.extend", "sys.path.insert")


def _check(file: SourceFile) -> Iterable[ast.expr]:
    yield from _changing_uses(file)
    for target in file.nodes(ast.Attribute, ast.Subscript):
        changed = target.value if isinstance(target, ast.Subscript) else target
        if not isinstance(target.ctx, ast.Load) and file.name_of(changed) == "sys.path":
            yield target


RULE = FileRule(
    why="Changing the import path or the working directory affects the whole process.",
    instead="Install the package, or pass an explicit path.",
    bad=(
        'import sys\n\nsys.path.insert(0, "lib")\n',
        'import sys\n\nsys.path += ["lib"]\n',
        'import os\n\nos.chdir("lib")\n',
    ),
    good=('import subprocess\n\nsubprocess.run(["make"], cwd="lib", timeout=60)\n',),
    check=_check,
)
