import ast
from collections.abc import Iterable

from netrules import FileRule, SourceFile

# Each call that can wait forever, and how many positional arguments include its timeout.
_NEVER_POSITIONAL = 1000
_WAITING_CALLS = {
    "socket.create_connection": 2,
    "urllib.request.urlopen": 3,
    **{
        f"subprocess.{name}": _NEVER_POSITIONAL
        for name in ("call", "check_call", "check_output", "run")
    },
    **{
        f"requests.{name}": _NEVER_POSITIONAL
        for name in ("delete", "get", "head", "options", "patch", "post", "put", "request")
    },
}


def _check(file: SourceFile) -> Iterable[ast.expr]:
    for call in file.nodes(ast.Call):
        timeout_position = _WAITING_CALLS.get(file.name_of(call.func) or "")
        if timeout_position is None or len(call.args) >= timeout_position:
            continue
        # A `**options` argument has no name, and may hold the timeout.
        if not any(option.arg in ("timeout", None) for option in call.keywords):
            yield call


RULE = FileRule(
    why="Without a timeout, a stuck process or server stops the program forever.",
    instead="Pass timeout=. If it must wait forever, say so with timeout=None.",
    bad=(
        'import subprocess\n\nsubprocess.run(["make"], check=True)\n',
        "from urllib.request import urlopen\n\nurlopen(url)\n",
    ),
    good=(
        'import subprocess\n\nsubprocess.run(["make"], check=True, timeout=60)\n',
        "import socket\n\nsocket.create_connection(address, 5)\n",
    ),
    check=_check,
)
