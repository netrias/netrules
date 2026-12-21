"""Read dataclass decorators."""

import ast

from netrules import SourceFile


def is_dataclass(file: SourceFile, kind: ast.ClassDef) -> bool:
    return any(
        file.name_of(decorator.func if isinstance(decorator, ast.Call) else decorator)
        == "dataclasses.dataclass"
        for decorator in kind.decorator_list
    )


def is_frozen(file: SourceFile, kind: ast.ClassDef) -> bool:
    return any(
        option.arg == "frozen"
        and isinstance(option.value, ast.Constant)
        and option.value.value is True
        for decorator in kind.decorator_list
        if isinstance(decorator, ast.Call)
        and file.name_of(decorator.func) == "dataclasses.dataclass"
        for option in decorator.keywords
    )
