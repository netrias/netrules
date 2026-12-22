import ast
from collections.abc import Iterable

from netrules import FileRule, SourceFile

_LOADERS = ("json.load", "json.loads", "tomllib.load", "tomllib.loads", "yaml.safe_load")


def _check(file: SourceFile) -> Iterable[ast.expr]:
    for subscript in file.nodes(ast.Subscript):
        if _is_loaded(file, subscript.value):
            yield subscript
    for call in file.nodes(ast.Call):
        if isinstance(call.func, ast.Attribute) and call.func.attr == "get":
            source = call.func.value
            if _is_loaded(file, source) or _defaults_to_dict(source):
                yield call


def _is_loaded(file: SourceFile, node: ast.expr) -> bool:
    return isinstance(node, ast.Call) and file.name_of(node.func) in _LOADERS


def _defaults_to_dict(node: ast.expr) -> bool:
    """Match `x.get("run", {})`, the first half of digging through nested documents."""

    match node:
        case ast.Call(func=ast.Attribute(attr="get"), args=[_, ast.Dict(keys=[])]):
            return True
        case _:
            return False


RULE = FileRule(
    why="Reading straight out of unparsed data fails far from the bad input, or not at all.",
    instead="Parse the document into a domain type first, then use its fields.",
    bad=(
        'import json\n\nname = json.loads(text)["name"]\n',
        'import json\n\nname = json.loads(text).get("name")\n',
        'name = document.get("run", {}).get("name")\n',
    ),
    good=("name = parse_run(text).name\n", "size = cache.get(run).get(step)\n"),
    check=_check,
)
