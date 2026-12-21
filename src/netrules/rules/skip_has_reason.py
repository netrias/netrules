import ast
from collections.abc import Iterable

from netrules import FileRule, SourceFile


def _check(file: SourceFile) -> Iterable[ast.expr]:
    for call in file.nodes(ast.Call):
        name = file.name_of(call.func)
        if name in ("pytest.skip", "pytest.mark.skip") and not _has_text([*call.args[:1]], call):
            yield call
        if name == "pytest.mark.skipif" and not _has_text([], call):
            yield call
    for marked in file.nodes(ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef):
        for decorator in marked.decorator_list:
            if file.name_of(decorator) == "pytest.mark.skip":
                yield decorator


def _has_text(positional: list[ast.expr], call: ast.Call) -> bool:
    named = [option.value for option in call.keywords if option.arg == "reason"]
    return any(not _is_blank(value) for value in positional + named)


def _is_blank(value: ast.expr) -> bool:
    if not isinstance(value, ast.Constant):
        return False
    return not isinstance(value.value, str) or value.value.strip() == ""


RULE = FileRule(
    why="Nobody can tell if a test skipped without a reason should run again.",
    instead="Say what is missing or broken in the skip's reason.",
    bad=(
        "import pytest\n\npytest.skip()\n",
        "import pytest\n\n\n@pytest.mark.skip\ndef test_upload() -> None: ...\n",
        "import pytest\n\nneeds_docker = pytest.mark.skipif(not DOCKER)\n",
    ),
    good=(
        'import pytest\n\npytest.skip("needs a case-sensitive filesystem")\n',
        "import pytest\n\nneeds_docker = pytest.mark.skipif(not DOCKER, reason=NO_DOCKER)\n",
    ),
    check=_check,
)
