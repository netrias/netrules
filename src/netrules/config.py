"""Read `[tool.netrules]` from a project's pyproject.toml."""

import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime, time
from enum import StrEnum
from pathlib import Path, PurePosixPath

from netrules.load import RuleBook, SetupError
from netrules.rule import RuleName

# Every value tomllib can return.
type _Toml = str | int | float | datetime | date | time | list[_Toml] | dict[str, _Toml]


class Level(StrEnum):
    FAIL = "fail"
    REVIEW = "review"


@dataclass(frozen=True)
class Block:
    """Rules for some directories or files, minus the exceptions."""

    targets: tuple[PurePosixPath, ...]
    exceptions: tuple[PurePosixPath, ...]
    rules: tuple[RuleName, ...]
    level: Level

    def covers(self, path: PurePosixPath) -> bool:
        return _inside(path, self.targets) and not _inside(path, self.exceptions)


@dataclass(frozen=True)
class Config:
    root: Path
    blocks: tuple[Block, ...]
    book: RuleBook

    def rules_for(self, path: PurePosixPath) -> Mapping[RuleName, Level]:
        """Combine every block that covers the path. `fail` wins over `review`."""

        levels: dict[RuleName, Level] = {}
        for block in self.blocks:
            if not block.covers(path):
                continue
            for name in block.rules:
                if levels.get(name) is not Level.FAIL:
                    levels[name] = block.level
        return levels


def read_config(root: Path) -> Config:
    """Read and check the config in `root`. Raises `SetupError` for any mistake in it."""

    settings = _settings(root / "pyproject.toml")
    _refuse_unknown_keys(settings, {"custom-rules", "apply"}, "[tool.netrules]")
    book = RuleBook(_custom_folder(root, settings.get("custom-rules")))
    entries = settings.get("apply")
    if not isinstance(entries, list) or not entries:
        raise SetupError("[tool.netrules] needs at least one [[tool.netrules.apply]] block")
    blocks = tuple(_block(root, book, _table(entry)) for entry in entries)
    used = {name for block in blocks for name in block.rules}
    unused = sorted(book.custom - used)
    if unused:
        raise SetupError(f"no block applies these custom rules: {', '.join(unused)}")
    return Config(root, blocks, book)


def _settings(path: Path) -> Mapping[str, _Toml]:
    try:
        document: Mapping[str, _Toml] = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise SetupError(f"{path} does not exist; run netrules from the project root") from None
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as error:
        raise SetupError(f"{path} is not valid TOML: {error}") from None
    settings = _table(document.get("tool", {})).get("netrules")
    if settings is None:
        raise SetupError(f"{path} has no [tool.netrules] table")
    return _table(settings)


def _custom_folder(root: Path, value: _Toml | None) -> Path | None:
    if value is None:
        return None
    if not isinstance(value, str) or not (root / value).is_dir():
        raise SetupError(f"custom-rules must name a directory; got {value!r}")
    return root / value


def _block(root: Path, book: RuleBook, entry: Mapping[str, _Toml]) -> Block:
    _refuse_unknown_keys(entry, {"in", "except", "rules", "level"}, "[[tool.netrules.apply]]")
    targets = _paths(root, "in", entry.get("in"))
    exceptions = _paths(root, "except", entry.get("except", []))
    rules = tuple(RuleName(name) for name in _strings("rules", entry.get("rules")))
    if not targets or not rules:
        raise SetupError("each [[tool.netrules.apply]] block needs `in` and `rules`")
    outside = [str(path) for path in exceptions if not _inside(path, targets)]
    if outside:
        raise SetupError(f"`except` is not inside `in`: {', '.join(outside)}")
    unknown = sorted(set(rules) - book.names)
    if unknown:
        raise SetupError(f"unknown rule: {', '.join(unknown)}")
    level = entry.get("level", Level.FAIL.value)
    if level not in list(Level):
        raise SetupError(f'level must be "fail" or "review"; got {level!r}')
    return Block(targets, exceptions, rules, Level(str(level)))


def _paths(root: Path, key: str, value: _Toml | None) -> tuple[PurePosixPath, ...]:
    paths = tuple(PurePosixPath(text) for text in _strings(key, value))
    for path in paths:
        if path.is_absolute() or ".." in path.parts:
            raise SetupError(f"`{key}` must stay inside the project: {path}")
        if not (root / path).exists():
            raise SetupError(f"`{key}` names a path that does not exist: {path}")
    return paths


def _strings(key: str, value: _Toml | None) -> tuple[str, ...]:
    if isinstance(value, list):
        texts = tuple(item for item in value if isinstance(item, str))
        if len(texts) == len(value):
            return texts
    raise SetupError(f"`{key}` must be a list of strings")


def _table(value: _Toml | None) -> Mapping[str, _Toml]:
    if not isinstance(value, dict):
        raise SetupError(f"expected a TOML table; got {value!r}")
    return value


def _refuse_unknown_keys(table: Mapping[str, _Toml], known: set[str], place: str) -> None:
    unknown = sorted(table.keys() - known)
    if unknown:
        raise SetupError(f"unknown key in {place}: {', '.join(unknown)}")


def _inside(path: PurePosixPath, places: tuple[PurePosixPath, ...]) -> bool:
    return any(path.is_relative_to(place) for place in places)
