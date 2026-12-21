import ast
from collections.abc import Iterable

from netrules import FileRule, SourceFile

_LOADERS = ("json.load", "json.loads", "tomllib.load", "tomllib.loads", "yaml.safe_load")


def _check(file: SourceFile) -> Iterable[ast.expr]:
    for subscript in file.nodes(ast.Subscript):
        loaded = subscript.value
        if isinstance(loaded, ast.Call) and file.name_of(loaded.func) in _LOADERS:
            yield subscript
    for call in file.nodes(ast.Call):
        if _is_get(call) and isinstance(call.func, ast.Attribute) and _is_get(call.func.value):
            yield call


def _is_get(node: ast.expr) -> bool:
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "get"
    )


RULE = FileRule(
    why="Reading straight out of unparsed data fails far from the bad input, or not at all.",
    instead="Parse the document into a domain type first, then use its fields.",
    bad=(
        'import json\n\nname = json.loads(text)["name"]\n',
        'name = document.get("run", {}).get("name")\n',
    ),
    good=("name = parse_run(text).name\n",),
    check=_check,
)
