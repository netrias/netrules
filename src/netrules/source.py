"""A parsed Python file, and the questions rules ask about it.

Each file is parsed and walked once. Every rule reads the same result.
"""

import ast
import io
import tokenize
from collections import defaultdict
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from functools import cached_property
from pathlib import PurePosixPath
from typing import Protocol


class Located(Protocol):
    """Anything with a position: a syntax node, a comment, or a `Position`."""

    @property
    def lineno(self) -> int: ...
    @property
    def col_offset(self) -> int: ...


@dataclass(frozen=True)
class Position:
    """A place that has no syntax node, such as the start of a file."""

    lineno: int = 1
    col_offset: int = 0


@dataclass(frozen=True)
class Comment:
    """One comment, with its leading `#`."""

    lineno: int
    col_offset: int
    text: str
    # True when nothing but the comment is on the line.
    stands_alone: bool


class SourceFile:
    """One parsed file. Raises `SyntaxError` when the text is not valid Python."""

    def __init__(self, path: PurePosixPath, text: str) -> None:
        self.path = path
        self.text = text
        self.tree = ast.parse(text, filename=str(path))

    # allow[no-varargs]: several types in one call, as isinstance takes them
    def nodes[N: ast.AST](self, *kinds: type[N]) -> Iterator[N]:
        """Yield every node of exactly these types."""

        for kind in kinds:
            for node in self._nodes_by_type.get(kind, ()):
                if isinstance(node, kind):
                    yield node

    def name_of(self, node: ast.expr) -> str | None:
        """Return the full dotted name an expression refers to, or None if it is not a name.

        Imports are followed, so with `from typing import cast as c`, `c` is `typing.cast`.
        A relative import keeps its leading dots. A name nothing imports is returned as written.
        Scopes are not tracked: an import inside one function applies to the whole file.
        """

        if isinstance(node, ast.Name):
            return self._imported.get(node.id, node.id)
        if isinstance(node, ast.Attribute):
            owner = self.name_of(node.value)
            return None if owner is None else f"{owner}.{node.attr}"
        return None

    @cached_property
    def references(self) -> Mapping[str, list[ast.expr]]:
        """Every use of a name or dotted name, by its full name. Imports are not uses.

        When the name is called, the use is the whole call. A dotted name counts only if the file
        imports its first part, so `random.choice` on a parameter named `random` does not.
        """

        found: defaultdict[str, list[ast.expr]] = defaultdict(list)
        calls = {id(call.func): call for call in self.nodes(ast.Call)}
        for node in self.nodes(ast.Name, ast.Attribute):
            name = self.name_of(node)
            if name is not None and (isinstance(node, ast.Name) or self._is_imported(node)):
                found[name].append(calls.get(id(node), node))
        return found

    @cached_property
    def comments(self) -> tuple[Comment, ...]:
        """Every comment in the file. Slow: check `text` for what you need first."""

        lines = io.StringIO(self.text).readline
        return tuple(
            Comment(*token.start, token.string, token.line[: token.start[1]].strip() == "")
            for token in tokenize.generate_tokens(lines)
            if token.type == tokenize.COMMENT
        )

    def _is_imported(self, node: ast.expr) -> bool:
        while isinstance(node, ast.Attribute):
            node = node.value
        return isinstance(node, ast.Name) and node.id in self._imported

    @cached_property
    def _nodes_by_type(self) -> Mapping[type[ast.AST], list[ast.AST]]:
        found: defaultdict[type[ast.AST], list[ast.AST]] = defaultdict(list)
        for node in ast.walk(self.tree):
            found[type(node)].append(node)
        return found

    @cached_property
    def _imported(self) -> Mapping[str, str]:
        names: dict[str, str] = {}
        for node in self.nodes(ast.Import):
            for alias in node.names:
                # `import a.b` binds `a`; `import a.b as c` binds `c` to `a.b`.
                first = alias.name.partition(".")[0]
                names[alias.asname or first] = alias.name if alias.asname else first
        for node in self.nodes(ast.ImportFrom):
            module = "." * node.level + (node.module or "")
            separator = "" if module.endswith(".") else "."
            for alias in node.names:
                names[alias.asname or alias.name] = f"{module}{separator}{alias.name}"
        return names


@dataclass(frozen=True)
class Project:
    """Every file that any config block covers."""

    files: tuple[SourceFile, ...]


def walk_scope(node: ast.AST) -> Iterator[ast.AST]:
    """Yield the nodes under `node`, without entering a nested function or class."""

    # A list, not recursion, so a very long expression cannot reach Python's recursion limit.
    waiting = [*ast.iter_child_nodes(node)]
    while waiting:
        child = waiting.pop()
        yield child
        if not isinstance(
            child, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef | ast.Lambda
        ):
            waiting.extend(ast.iter_child_nodes(child))
