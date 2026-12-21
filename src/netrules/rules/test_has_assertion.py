import ast
from collections.abc import Iterable, Mapping

from netrules import FileRule, SourceFile

_ASSERTING_CALLS = frozenset(
    {"playwright.async_api.expect", "playwright.sync_api.expect"}
    | {f"pytest.{name}" for name in ("deprecated_call", "fail", "raises", "warns")}
)
_Function = ast.FunctionDef | ast.AsyncFunctionDef


def _check(file: SourceFile) -> Iterable[ast.stmt]:
    functions = [*file.nodes(ast.FunctionDef, ast.AsyncFunctionDef)]
    if not any(function.name.startswith("test_") for function in functions):
        return
    calls = {id(function): _called_names(file, function) for function in functions}
    asserting = _asserting_functions(functions, calls)
    for function in functions:
        if function.name.startswith("test_") and id(function) not in asserting:
            yield function


def _asserting_functions(
    functions: list[_Function], calls: Mapping[int, frozenset[str]]
) -> set[int]:
    """Find functions that assert, or that call a function in this file that does."""

    asserting = {
        id(function)
        for function in functions
        if any(isinstance(node, ast.Assert) for node in ast.walk(function))
        or any(_asserts_by_name(name) for name in calls[id(function)])
    }
    while True:
        names = {function.name for function in functions if id(function) in asserting}
        added = {
            id(function)
            for function in functions
            if id(function) not in asserting
            and any(name.rpartition(".")[2] in names for name in calls[id(function)])
        }
        if not added:
            return asserting
        asserting |= added


def _called_names(file: SourceFile, function: _Function) -> frozenset[str]:
    names = (_called(file, node) for node in ast.walk(function) if isinstance(node, ast.Call))
    return frozenset(name for name in names if name is not None)


def _called(file: SourceFile, call: ast.Call) -> str | None:
    name = file.name_of(call.func)
    # `make_page().assert_ready()` has no full name, but its method name is enough.
    if name is None and isinstance(call.func, ast.Attribute):
        return call.func.attr
    return name


def _asserts_by_name(name: str) -> bool:
    return name in _ASSERTING_CALLS or name.rpartition(".")[2].lstrip("_").startswith("assert")


RULE = FileRule(
    why="A test with no assertion passes even when the behavior is wrong.",
    instead="Assert the exact outcome. A helper that asserts counts: name it assert_... if it "
    "is in another file.",
    bad=("def test_save() -> None:\n    save(run)\n",),
    good=(
        "def test_save() -> None:\n    assert save(run) == SAVED\n",
        "from playwright.sync_api import expect\n\n\n"
        "def test_page(page: Page) -> None:\n    expect(page).to_have_title('Runs')\n",
        "def test_save() -> None:\n    _saves(run)\n\n\n"
        "def _saves(run: Run) -> None:\n    assert save(run) == SAVED\n",
    ),
    check=_check,
)
