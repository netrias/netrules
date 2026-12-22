import ast
import re
from collections.abc import Iterable, Iterator

from netrules import FileRule, SourceFile

_LOG_METHODS = frozenset(
    {"critical", "debug", "error", "exception", "info", "log", "warn", "warning"}
)
_SECRET = re.compile(
    r"(?:^|_)(?:password|passwd|secret|credentials?|api_key|private_key"
    r"|(?:access|auth|bearer|lease|refresh)_token)$",
    re.IGNORECASE,
)
_LOGGER = re.compile(r"(?:^|_)log(?:ger|ging)?$", re.IGNORECASE)
# These calls keep the secret readable. Any other call, such as len() or redact(), may not.
_REVEALING_CALLS = ("format", "repr", "str")


def _check(file: SourceFile) -> Iterable[ast.expr]:
    for call in file.nodes(ast.Call):
        if _is_output(file, call) and any(_reveals_secret(file, value) for value in _inputs(call)):
            yield call


def _is_output(file: SourceFile, call: ast.Call) -> bool:
    if file.name_of(call.func) == "print":
        return True
    if not isinstance(call.func, ast.Attribute) or call.func.attr not in _LOG_METHODS:
        return False
    owner = call.func.value
    if isinstance(owner, ast.Call):
        return file.name_of(owner.func) in ("logging.getLogger", "structlog.get_logger")
    return _LOGGER.search((file.name_of(owner) or "").rpartition(".")[2]) is not None


def _inputs(call: ast.Call) -> Iterator[ast.expr]:
    yield from call.args
    yield from (option.value for option in call.keywords)


def _reveals_secret(file: SourceFile, node: ast.AST) -> bool:
    """Say if the text of a secret-named value would reach the output."""

    match node:
        case (
            ast.Name(id=name)
            | ast.Attribute(attr=name)
            | ast.Subscript(slice=ast.Constant(value=str(name)))
        ):
            return _SECRET.search(name) is not None
        case ast.Compare() | ast.UnaryOp(op=ast.Not()):
            return False
        case ast.IfExp():
            parts = iter((node.body, node.orelse))
        case ast.Call():
            parts = _inputs(node) if _keeps_text(file, node) else iter(())
        case _:
            parts = ast.iter_child_nodes(node)
    return any(_reveals_secret(file, part) for part in parts)


def _keeps_text(file: SourceFile, call: ast.Call) -> bool:
    is_format = isinstance(call.func, ast.Attribute) and call.func.attr == "format"
    return is_format or file.name_of(call.func) in _REVEALING_CALLS


RULE = FileRule(
    why="Logs are copied and kept widely, so a secret in a log is a leaked secret.",
    instead="Log a safe fact about it, such as its name or whether it is set.",
    bad=(
        'logger.info("signing in with %s", password)\n',
        'print(f"key: {settings.api_key}")\n',
        'log.error("refused", extra={"lease": lease_token})\n',
    ),
    good=(
        'logger.info("signing in as %s", user_name)\n',
        'logger.info("password set: %s", password is not None)\n',
        'logger.info("password set: %s", not password)\n',
        'logger.info("password %s", "set" if password else "missing")\n',
    ),
    check=_check,
)
