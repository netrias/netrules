"""Run a project's rules over its files."""

import ast
import os
import tokenize
from collections import defaultdict
from collections.abc import Iterable, Iterator, Mapping
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from netrules.allow import Allow, allows
from netrules.config import Config, Level, read_config
from netrules.load import SetupError
from netrules.rule import FileRule, ProjectRule, RuleName
from netrules.source import Located, Project, SourceFile

# Starting worker processes costs more than it saves below this many files.
_FEW_FILES = 60
_MOST_WORKERS = 8
_ALLOW_COMMENT = RuleName("allow-comment")


@dataclass(frozen=True, order=True)
class Finding:
    path: PurePosixPath
    line: int
    column: int
    rule: RuleName
    level: Level
    message: str


@dataclass(frozen=True)
class Report:
    findings: tuple[Finding, ...]
    file_count: int


@dataclass(frozen=True)
class _Hit:
    path: PurePosixPath
    rule: RuleName
    line: int
    last_line: int
    column: int

    def is_on(self, line: int) -> bool:
        return self.line <= line <= self.last_line


@dataclass(frozen=True)
class _FileAllow:
    path: PurePosixPath
    allow: Allow


@dataclass(frozen=True)
class _Result:
    hits: tuple[_Hit, ...]
    allows: tuple[_FileAllow, ...]


@dataclass(frozen=True)
class _FileRule:
    """One rule in one file, to look up its hits and its allowed lines."""

    path: PurePosixPath
    rule: RuleName


def check_project(config: Config) -> Report:
    """Return every finding that no comment allows, in file order."""

    paths = _covered_files(config)
    if len(paths) < _FEW_FILES:
        results = [_check_files(config, paths), _check_whole_project(config, paths)]
    else:
        results = _check_in_parallel(config, paths)
    levels = {path: config.rules_for(path) for path in paths}
    hits = [hit for result in results for hit in result.hits if hit.rule in levels[hit.path]]
    comments = [comment for result in results for comment in result.allows]
    findings = [*_not_allowed(config, levels, hits, comments), *_bad_allows(config, hits, comments)]
    return Report(tuple(sorted(findings)), len(paths))


def _covered_files(config: Config) -> list[PurePosixPath]:
    covered: set[PurePosixPath] = set()
    for block in config.blocks:
        found = {path for target in block.targets for path in _python_files(config.root, target)}
        kept = {path for path in found if block.covers(path)}
        if not kept:
            places = ", ".join(str(target) for target in block.targets)
            raise SetupError(f"a block covers no Python files: in {places}")
        covered |= kept
    return sorted(covered)


def _python_files(root: Path, target: PurePosixPath) -> Iterator[PurePosixPath]:
    if (root / target).is_file():
        yield target
        return
    for folder, subfolders, names in os.walk(root / target):
        # Hidden folders hold tools and caches, such as .venv.
        subfolders[:] = [name for name in subfolders if not name.startswith(".")]
        inside = PurePosixPath(Path(folder).relative_to(root).as_posix())
        yield from (inside / name for name in names if name.endswith(".py"))


def _check_in_parallel(config: Config, paths: list[PurePosixPath]) -> list[_Result]:
    workers = min(os.cpu_count() or 1, _MOST_WORKERS)
    # Deal files out by size, so the shares take about the same time.
    by_size = sorted(paths, key=lambda path: (config.root / path).stat().st_size, reverse=True)
    share_count = workers * 3
    shares = [by_size[start::share_count] for start in range(share_count)]
    # A rule holds functions, which cannot be sent to a process. Each worker reads the config.
    with ProcessPoolExecutor(workers, initializer=_start_worker, initargs=(config.root,)) as pool:
        whole = pool.submit(_whole_project_in_worker, paths)
        return [*pool.map(_files_in_worker, shares), whole.result()]


_worker_configs: list[Config] = []


def _start_worker(root: Path) -> None:
    _worker_configs.append(read_config(root))


def _files_in_worker(paths: list[PurePosixPath]) -> _Result:
    return _check_files(_worker_configs[0], paths)


def _whole_project_in_worker(paths: list[PurePosixPath]) -> _Result:
    return _check_whole_project(_worker_configs[0], paths)


def _check_files(config: Config, paths: list[PurePosixPath]) -> _Result:
    hits: list[_Hit] = []
    comments: list[_FileAllow] = []
    for path in paths:
        file = _parse(config.root, path)
        comments.extend(_FileAllow(path, allow) for allow in allows(file))
        for name in config.rules_for(path):
            rule = config.book.rule(name)
            if isinstance(rule, FileRule):
                hits.extend(_file_hits(name, rule, file))
    return _Result(tuple(hits), tuple(comments))


def _file_hits(name: RuleName, rule: FileRule, file: SourceFile) -> list[_Hit]:
    try:
        return [_hit(file.path, name, at) for at in rule.check(file)]
    except Exception as error:
        error.add_note(f"while {name} checked {file.path}")
        raise


def _check_whole_project(config: Config, paths: list[PurePosixPath]) -> _Result:
    names = {name for block in config.blocks for name in block.rules}
    rules = {name: config.book.rule(name) for name in names}
    chosen = {name: rule for name, rule in rules.items() if isinstance(rule, ProjectRule)}
    if not chosen:
        return _Result((), ())
    project = Project(tuple(_parse(config.root, path) for path in paths))
    hits = (
        _hit(place.file.path, name, place.at)
        for name, rule in chosen.items()
        for place in rule.check(project)
    )
    return _Result(tuple(hits), ())


def _parse(root: Path, path: PurePosixPath) -> SourceFile:
    try:
        # This reads the file as Python does, with its byte-order mark or coding line.
        with tokenize.open(root / path) as source:
            return SourceFile(path, source.read())
    except (SyntaxError, ValueError) as error:
        raise SetupError(f"{path} is not valid Python: {error}") from None
    except OSError as error:
        raise SetupError(f"{path} cannot be read: {error}") from None


def _hit(path: PurePosixPath, rule: RuleName, at: Located) -> _Hit:
    return _Hit(path, rule, at.lineno, _last_line(at), at.col_offset + 1)


def _last_line(at: Located) -> int:
    """Return the last line of a node, or of its header if it has a body."""

    match at:
        case ast.FunctionDef() | ast.AsyncFunctionDef() | ast.ClassDef() | ast.ExceptHandler():
            return max(at.lineno, at.body[0].lineno - 1)
        case ast.expr() | ast.stmt():
            return at.end_lineno or at.lineno
        case _:
            return at.lineno


def _not_allowed(
    config: Config,
    levels: Mapping[PurePosixPath, Mapping[RuleName, Level]],
    hits: Iterable[_Hit],
    comments: Iterable[_FileAllow],
) -> Iterator[Finding]:
    allowed_lines: defaultdict[_FileRule, list[int]] = defaultdict(list)
    for comment in comments:
        if comment.allow.has_reason:
            for rule in comment.allow.rules:
                allowed_lines[_FileRule(comment.path, rule)].append(comment.allow.covered_line)
    for hit in hits:
        if not any(hit.is_on(line) for line in allowed_lines[_FileRule(hit.path, hit.rule)]):
            level = levels[hit.path][hit.rule]
            instead = config.book.rule(hit.rule).instead
            yield Finding(hit.path, hit.line, hit.column, hit.rule, level, instead)


def _bad_allows(
    config: Config, hits: Iterable[_Hit], comments: Iterable[_FileAllow]
) -> Iterator[Finding]:
    found: defaultdict[_FileRule, list[_Hit]] = defaultdict(list)
    for hit in hits:
        found[_FileRule(hit.path, hit.rule)].append(hit)
    for comment in comments:
        allow = comment.allow
        unknown = sorted(allow.rules - config.book.names)
        unused = [
            rule
            for rule in sorted(allow.rules)
            if not any(
                hit.is_on(allow.covered_line) for hit in found[_FileRule(comment.path, rule)]
            )
        ]
        if unknown:
            message = f"Unknown rule: {', '.join(unknown)}"
        elif not allow.has_reason:
            message = "Give a reason: # allow[rule-name]: reason"
        elif unused:
            message = f"Delete this; it allows nothing here: {', '.join(unused)}"
        else:
            continue
        column = allow.col_offset + 1
        yield Finding(comment.path, allow.lineno, column, _ALLOW_COMMENT, Level.FAIL, message)
