import ast
from collections.abc import Iterable, Iterator, Mapping

from netrules import FileRule, SourceFile

_ASSERTING_CALLS = frozenset(
    {"playwright.async_api.expect", "playwright.sync_api.expect"}
    | {f"pytest.{name}" for name in ("deprecated_call", "fail", "raises", "warns")}
)
_Function = ast.FunctionDef | ast.AsyncFunctionDef


def _check(file: SourceFile) -> Iterable[ast.stmt]:
    tests = [*_tests(file, file.tree)]
    if not tests:
        return
    functions = [*file.nodes(ast.FunctionDef, ast.AsyncFunctionDef)]
    calls = {id(function): _called_names(file, function) for function in functions}
    asserting = _asserting_functions(file, functions, calls)
    for test in tests:
        if id(test) not in asserting:
            yield test


def _tests(file: SourceFile, parent: ast.AST) -> Iterator[_Function]:
    """Yield the test functions, not fixtures, nested functions, or methods of plain classes."""

    for item in ast.iter_child_nodes(parent):
        if isinstance(item, _Function):
            fixture = any(_is_fixture(file, decorator) for decorator in item.decorator_list)
            if item.name.startswith("test_") and not fixture:
                yield item
        elif isinstance(item, ast.expr):
            continue
        elif not isinstance(item, ast.ClassDef) or _may_hold_tests(item):
            yield from _tests(file, item)


def _is_fixture(file: SourceFile, decorator: ast.expr) -> bool:
    maker = decorator.func if isinstance(decorator, ast.Call) else decorator
    return file.name_of(maker) in ("pytest.fixture", "pytest_asyncio.fixture")


def _may_hold_tests(kind: ast.ClassDef) -> bool:
    """A base class may be a TestCase from another file, so a class with any base counts."""

    return kind.name.startswith("Test") or bool(kind.bases)


def _asserting_functions(
    file: SourceFile, functions: list[_Function], calls: Mapping[int, frozenset[str]]
) -> set[int]:
    """Find functions that assert, or that call a function in this file that does."""

    asserting = {
        id(function)
        for function in functions
        if any(_asserts(file, node) for node in ast.walk(function))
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


def _asserts(file: SourceFile, node: ast.AST) -> bool:
    if isinstance(node, ast.Raise) and node.exc is not None:
        raised = node.exc.func if isinstance(node.exc, ast.Call) else node.exc
        return file.name_of(raised) == "AssertionError"
    return isinstance(node, ast.Assert)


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
    last = name.rpartition(".")[2]
    return name in _ASSERTING_CALLS or name == "self.fail" or last.lstrip("_").startswith("assert")


RULE = FileRule(
    why="A test with no assertion passes even when the behavior is wrong.",
    instead="Assert the exact outcome. A helper that asserts counts: name it assert_... if it "
    "is in another file.",
    bad=(
        "def test_save() -> None:\n    save(run)\n",
        "class TestSave:\n    def test_new_run(self) -> None:\n        save(run)\n",
        "class RunTests(AppTestCase):\n    def test_new_run(self) -> None:\n        save(run)\n",
        "if ON_MAC:\n\n    def test_save() -> None:\n        save(run)\n",
    ),
    good=(
        "def test_save() -> None:\n    assert save(run) == SAVED\n",
        "from playwright.sync_api import expect\n\n\n"
        "def test_page(page: Page) -> None:\n    expect(page).to_have_title('Runs')\n",
        "def test_save() -> None:\n    _saves(run)\n\n\n"
        "def _saves(run: Run) -> None:\n    assert save(run) == SAVED\n",
        "import pytest\n\n\n@pytest.fixture\ndef test_client() -> Client:\n    return Client()\n",
        "class FakeServer:\n    def test_connection(self) -> bool:\n        return True\n",
        "def test_wait() -> None:\n    if not wait():\n        raise AssertionError('late')\n",
    ),
    check=_check,
)
