"""Run the `netrules` command on small projects, as a user does."""

import subprocess
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[1]
_CAST = "from typing import cast\n\nname = cast(str, 1)\n"
_NO_CAST = """
[[tool.netrules.apply]]
in = ["src"]
rules = ["no-cast"]
"""
_NO_CAST_OUTSIDE_ADAPTERS = """
[[tool.netrules.apply]]
in = ["src"]
except = ["src/adapters"]
rules = ["no-cast"]
"""
_CAST_FINDING = "no-cast: Parse the value where it enters the program, so its type is proved."
_HINT = "Run `netrules explain <rule>` for the reason and examples."
_ONE_READER = """
from netrules import FileRule, uses

from ._names import READER

RULE = FileRule(
    why="One reader applies the size limits.",
    instead="Call read_description.",
    bad=("import h5py\\n\\nh5py.File('x')\\n",),
    good=("read_description(path)\\n",),
    check=uses(READER),
)
"""
_NO_ORPHANS = """
import ast

from netrules import Place, Position, ProjectRule


def _check(project):
    imported = {
        alias.name
        for file in project.files
        for node in file.nodes(ast.Import)
        for alias in node.names
    }
    for file in project.files:
        if file.path.stem != "main" and file.path.stem not in imported:
            yield Place(file, Position())


RULE = ProjectRule(
    why="Nothing runs an orphan.",
    instead="Delete it.",
    bad=({"main.py": "", "lost.py": ""},),
    good=({"main.py": "import used\\n", "used.py": ""},),
    check=_check,
)
"""


@dataclass(frozen=True)
class _Outcome:
    status: int
    out: str
    err: str


def test_every_shared_rule_finds_its_bad_examples_and_accepts_its_good_ones() -> None:
    # Given this repository, whose rules each carry examples
    # When the rules are tested
    outcome = _netrules(_ROOT, "test")

    # Then every example gives the result its rule promises
    assert outcome == _Outcome(0, "24 rules tested: 0 problems.\n", "")


def test_a_finding_names_the_place_and_the_fix_and_fails_the_check(tmp_path: Path) -> None:
    # Given a project with one cast in a directory that forbids casts
    _write(tmp_path, _NO_CAST, {"src/app.py": _CAST})

    # When the project is checked
    outcome = _netrules(tmp_path, "check")

    # Then the output gives the exact place and the fix, and the status is 1
    summary = f"1 files checked: 1 to fix, 0 to review.\n{_HINT}\n"
    assert outcome == _Outcome(1, f"src/app.py:3:8 {_CAST_FINDING}\n{summary}", "")


def test_a_rule_skips_only_the_excepted_directory(tmp_path: Path) -> None:
    # Given the same cast in the adapters, which may cast, and in the domain, which may not
    files = {"src/adapters/s3.py": _CAST, "src/domain/run.py": _CAST}
    _write(tmp_path, _NO_CAST_OUTSIDE_ADAPTERS, files)

    # When the project is checked
    outcome = _netrules(tmp_path, "check")

    # Then only the domain's cast is found
    assert _findings(outcome) == [f"src/domain/run.py:3:8 {_CAST_FINDING}"]


def test_a_review_finding_is_printed_but_does_not_fail_the_check(tmp_path: Path) -> None:
    # Given a rule applied at the review level
    _write(tmp_path, _NO_CAST + 'level = "review"\n', {"src/app.py": _CAST})

    # When the project is checked
    outcome = _netrules(tmp_path, "check")

    # Then the finding is printed and the status is 0
    review = _CAST_FINDING.replace("no-cast:", "no-cast (review):")
    assert _findings(outcome) == [f"src/app.py:3:8 {review}"]
    assert outcome.status == 0


def test_fail_wins_when_two_blocks_apply_the_same_rule(tmp_path: Path) -> None:
    # Given one block that fails on casts and a later one that only reviews them
    config = _NO_CAST + _NO_CAST + 'level = "review"\n'
    _write(tmp_path, config, {"src/app.py": _CAST})

    # When the project is checked
    outcome = _netrules(tmp_path, "check")

    # Then there is one finding, and it fails the check
    assert _findings(outcome) == [f"src/app.py:3:8 {_CAST_FINDING}"]
    assert outcome.status == 1


@pytest.mark.parametrize(
    "text",
    [
        _CAST.replace("1)\n", "1)  # allow[no-cast]: the library ships no types\n"),
        _CAST.replace("name =", "# allow[no-cast]: the library ships\n# no types\nname ="),
        _CAST.replace(
            "(str, 1)", "(str, a).b(\n    1\n)  # allow[no-cast]: the library ships no types"
        ),
        _CAST.replace("1)\n", "1)  # noqa: S1  # allow[no-cast]: the library ships no types\n"),
    ],
    ids=["same line", "line above", "end of statement", "after a marker"],
)
def test_an_allow_comment_with_a_reason_accepts_the_finding(tmp_path: Path, text: str) -> None:
    # Given a cast with an exception that says why
    _write(tmp_path, _NO_CAST, {"src/app.py": text})

    # When the project is checked
    outcome = _netrules(tmp_path, "check")

    # Then nothing is reported
    assert outcome == _Outcome(0, "1 files checked: 0 to fix, 0 to review.\n", "")


@pytest.mark.parametrize(
    ("text", "line"),
    [
        ("x = cast(\n    A,\n    cast(B, y),  # allow[no-cast]: only this one\n)\n", 3),
        ("if cast(A, y):\n    save()  # allow[no-cast]: only the body\n", 3),
    ],
    ids=["inside a statement", "inside a body"],
)
def test_an_allow_comment_does_not_reach_outside_its_own_lines(
    tmp_path: Path, text: str, line: int
) -> None:
    # Given a cast outside the lines that an exception covers
    _write(tmp_path, _NO_CAST, {"src/app.py": f"from typing import cast\n\n{text}"})

    # When the project is checked
    outcome = _netrules(tmp_path, "check")

    # Then that cast is still reported
    casts = [found for found in _findings(outcome) if found.endswith(_CAST_FINDING)]
    assert [found.split(":")[1] for found in casts] == [str(line)]


@pytest.mark.parametrize(
    "header",
    [
        "try:\n    {body}\nfinally:\n    pass",
        "try:\n    {body}\nexcept* E:\n    pass",
        "match cast(A, y):\n    case _:\n        {body}",
        "if cast(A, y):\n    {body}",
        "for a in cast(A, y):\n    {body}",
        "while cast(A, y):\n    {body}",
        "with cast(A, y):\n    {body}",
        "class B(cast(A, y)):\n    {body}",
        "def f(a=cast(A, y)):\n    {body}",
        "async def f(a=cast(A, y)):\n    {body}",
        "async for a in cast(A, y):\n    {body}",
        "async with cast(A, y):\n    {body}",
    ],
)
def test_an_allow_comment_above_a_statement_does_not_cover_its_body(
    tmp_path: Path, header: str
) -> None:
    # Given an exception above a statement whose body also has a cast
    text = header.format(body="found = cast(A, z)")
    comment = "# allow[no-cast]: only the header"
    _write(tmp_path, _NO_CAST, {"src/app.py": f"from typing import cast\n\n{comment}\n{text}\n"})

    # When the project is checked
    outcome = _netrules(tmp_path, "check")

    # Then exactly the body's cast is reported
    body_line = text[: text.index("found")].count("\n") + 4
    casts = [found for found in _findings(outcome) if found.endswith(_CAST_FINDING)]
    assert [found.split(":")[1] for found in casts] == [str(body_line)]


@pytest.mark.parametrize(
    "text",
    [
        "def save(\n    *rows\n) -> (\n    None\n): ...  {comment}\n",
        "def save(\n    *rows,\n):  {comment}\n\n    # Save them.\n    ...\n",
    ],
    ids=["body on the last header line", "comment and blank line before the body"],
)
def test_an_allow_comment_covers_a_header_however_its_body_is_placed(
    tmp_path: Path, text: str
) -> None:
    # Given a wrapped function header with the exception on its last line
    source = text.format(comment="# allow[no-varargs]: rows read best this way")
    _write(tmp_path, _NO_CAST.replace("no-cast", "no-varargs"), {"src/app.py": source})

    # When the project is checked
    outcome = _netrules(tmp_path, "check")

    # Then the function is accepted
    assert outcome == _Outcome(0, "1 files checked: 0 to fix, 0 to review.\n", "")


@pytest.mark.parametrize("below", ["", '"""Doc."""\n'], ids=["only the comment", "code below"])
def test_an_allow_comment_on_line_one_covers_a_finding_about_the_whole_file(
    tmp_path: Path, below: str
) -> None:
    # Given an orphan file whose first line says why it stays
    config = 'custom-rules = "rules"\n' + _NO_CAST.replace("no-cast", "no-orphans")
    text = f"# allow[no-orphans]: the installer runs it\n{below}"
    _write(tmp_path, config, {"rules/no_orphans.py": _NO_ORPHANS, "src/lost.py": text})

    # When the project is checked
    outcome = _netrules(tmp_path, "check")

    # Then the orphan is accepted
    assert outcome == _Outcome(0, "1 files checked: 0 to fix, 0 to review.\n", "")


def test_an_allow_comment_covers_a_wrapped_and_decorated_function_header(tmp_path: Path) -> None:
    # Given two functions that break a rule, with the exception in either place that covers them
    header = "@cached\ndef save{number}(\n    *rows,\n):{end}\n    ...\n"
    comment = "# allow[no-varargs]: rows read best this way"
    text = f"{comment}\n{header.format(number=1, end='')}" + header.format(
        number=2, end=f"  {comment}"
    )
    _write(tmp_path, _NO_CAST.replace("no-cast", "no-varargs"), {"src/app.py": text})

    # When the project is checked
    outcome = _netrules(tmp_path, "check")

    # Then both are accepted
    assert outcome == _Outcome(0, "1 files checked: 0 to fix, 0 to review.\n", "")


@pytest.mark.parametrize(
    "comment",
    ["# allow[no-cast, no-hasattr]: both", "# allow[no-cast]: one  # allow[no-hasattr]: two"],
)
def test_an_allow_comment_accepts_only_the_rules_it_names_in_its_own_file(
    tmp_path: Path, comment: str
) -> None:
    # Given a line that breaks three rules in two files, and an exception for two rules in one file
    config = _NO_CAST.replace('"no-cast"', '"no-cast", "no-hasattr", "no-default-getattr"')
    line = 'x = cast(int, hasattr(a, "b")), getattr(a, "b", 0)'
    start = "from typing import cast\n\n"
    files = {"src/a.py": f"{start}{line}  {comment}\n", "src/b.py": f"{start}{line}\n"}
    _write(tmp_path, config, files)

    # When the project is checked
    outcome = _netrules(tmp_path, "check")

    # Then the third rule still reports the first file, and all three report the second
    assert [line.split(":")[0] + line.split(" ")[1] for line in _findings(outcome)] == [
        "src/a.pyno-default-getattr:",
        "src/b.pyno-cast:",
        "src/b.pyno-hasattr:",
        "src/b.pyno-default-getattr:",
    ]


def test_an_allow_comment_with_a_misspelled_rule_says_so(tmp_path: Path) -> None:
    # Given an exception whose rule does not exist
    _write(tmp_path, _NO_CAST, {"src/app.py": "name = 1  # allow[no-cats]: typo\n"})

    # When the project is checked
    outcome = _netrules(tmp_path, "check")

    # Then the message names the unknown rule
    assert _findings(outcome) == ["src/app.py:1:11 allow-comment: Unknown rule: no-cats"]


@pytest.mark.parametrize("comment", ["# allow[no-cast]", "# allow[no-cast] a missing colon"])
def test_an_allow_comment_without_a_reason_allows_nothing(tmp_path: Path, comment: str) -> None:
    # Given a cast with an exception that gives no reason
    text = _CAST.replace("1)\n", f"1)  {comment}\n")
    _write(tmp_path, _NO_CAST, {"src/app.py": text})

    # When the project is checked
    outcome = _netrules(tmp_path, "check")

    # Then both the cast and the comment are reported
    assert _findings(outcome) == [
        f"src/app.py:3:8 {_CAST_FINDING}",
        "src/app.py:3:22 allow-comment: Give a reason: # allow[rule-name]: reason",
    ]


def test_an_allow_comment_that_is_no_longer_needed_is_reported(tmp_path: Path) -> None:
    # Given an exception on a line that breaks no rule
    _write(tmp_path, _NO_CAST, {"src/app.py": "name = 1  # allow[no-cast]: once needed\n"})

    # When the project is checked
    outcome = _netrules(tmp_path, "check")

    # Then the comment is reported
    message = "Delete this; it allows nothing here: no-cast"
    assert _findings(outcome) == [f"src/app.py:1:11 allow-comment: {message}"]


def test_custom_rules_see_one_file_or_the_whole_project(tmp_path: Path) -> None:
    # Given one custom rule about a single file, with a helper module, and one that compares files
    config = """
custom-rules = "rules"

[[tool.netrules.apply]]
in = ["src"]
rules = ["one-reader", "no-orphans"]
"""
    files = {
        "rules/one_reader.py": _ONE_READER,
        "rules/_names.py": 'READER = "h5py.File"\n',
        "rules/no_orphans.py": _NO_ORPHANS,
        "src/main.py": "import used\n",
        "src/used.py": "import h5py as h\n\nh.File('x')\n",
        "src/lost.py": "",
    }
    _write(tmp_path, config, files)

    # When the rules are tested and the project is checked
    tested = _netrules(tmp_path, "test")
    checked = _netrules(tmp_path, "check")

    # Then the examples hold, and each rule reports its own finding
    assert tested == _Outcome(0, "26 rules tested: 0 problems.\n", "")
    assert _findings(checked) == [
        "src/lost.py:1:1 no-orphans: Delete it.",
        "src/used.py:3:1 one-reader: Call read_description.",
    ]


def test_a_project_rule_reads_every_covered_file_but_reports_only_in_its_block(
    tmp_path: Path,
) -> None:
    # Given a project rule for one folder, with an orphan inside and outside it, and a file there
    # that only code outside the folder imports
    config = """
custom-rules = "rules"

[[tool.netrules.apply]]
in = ["src/inner"]
rules = ["no-orphans"]

[[tool.netrules.apply]]
in = ["src"]
rules = ["no-cast"]
"""
    files = {
        "rules/no_orphans.py": _NO_ORPHANS,
        "src/main.py": "import used\n",
        "src/lost_outside.py": "",
        "src/inner/used.py": "",
        "src/inner/lost_inside.py": "",
    }
    _write(tmp_path, config, files)

    # When the project is checked
    outcome = _netrules(tmp_path, "check")

    # Then only the orphan in the rule's own folder is reported
    assert _findings(outcome) == ["src/inner/lost_inside.py:1:1 no-orphans: Delete it."]


def test_files_python_can_read_are_checked_and_hidden_folders_are_not(tmp_path: Path) -> None:
    # Given a file with a byte-order mark, one in another encoding, and one in a hidden folder
    _write(tmp_path, _NO_CAST, {"src/.venv/lib.py": _CAST})
    (tmp_path / "src/mark.py").write_text(_CAST, encoding="utf-8-sig")
    latin = f"# -*- coding: latin-1 -*-\n# caf\u00e9\n{_CAST}"
    (tmp_path / "src/latin.py").write_text(latin, encoding="latin-1")

    # When the project is checked
    outcome = _netrules(tmp_path, "check")

    # Then the cast is found in both readable files and nowhere else
    assert _findings(outcome) == [
        f"src/latin.py:5:8 {_CAST_FINDING}",
        f"src/mark.py:3:8 {_CAST_FINDING}",
    ]


def test_a_crashing_rule_is_named_and_does_not_look_like_findings(tmp_path: Path) -> None:
    # Given a custom rule with a bug
    config = 'custom-rules = "rules"\n' + _NO_CAST.replace("no-cast", "one-reader")
    rule = _ONE_READER.replace("check=uses(READER)", "check=lambda file: {}[READER]")
    helper = 'READER = "h5py.File"\n'
    files = {"rules/one_reader.py": rule, "rules/_names.py": helper, "src/app.py": ""}
    _write(tmp_path, config, files)

    # When the project is checked
    outcome = _netrules(tmp_path, "check")

    # Then the traceback names the rule and the file, and the status is 2
    assert outcome.err.endswith("KeyError: 'h5py.File'\nwhile one-reader checked src/app.py\n")
    assert (outcome.status, outcome.out) == (2, "")


def test_a_large_project_gets_the_same_findings_from_parallel_workers(tmp_path: Path) -> None:
    # Given enough files to start worker processes, and both kinds of rule
    config = """
custom-rules = "rules"

[[tool.netrules.apply]]
in = ["src"]
rules = ["no-cast", "no-orphans"]
"""
    names = [f"m{number:03}" for number in range(100)]
    files = {f"src/{name}.py": _CAST for name in names}
    files["src/main.py"] = "".join(f"import {name}\n" for name in names[1:])
    files["rules/no_orphans.py"] = _NO_ORPHANS
    _write(tmp_path, config, files)

    # When the project is checked
    outcome = _netrules(tmp_path, "check")

    # Then every file's finding is there once, in file order
    casts = [f"src/{name}.py:3:8 {_CAST_FINDING}" for name in names]
    assert _findings(outcome) == ["src/m000.py:1:1 no-orphans: Delete it.", *casts]


@pytest.mark.parametrize(
    ("before", "after", "problem"),
    [
        ("h5py.File('x')", "h5py.is_hdf5('x')", "bad example 1 has 0 findings, not 1"),
        (
            "read_description(path)",
            "import h5py; h5py.File",
            "good example 1 has 1 findings, not 0",
        ),
        ('("read_description(path)\\n",)', "()", "needs at least one bad and one good example"),
    ],
)
def test_a_rule_that_disagrees_with_its_examples_fails_its_test(
    tmp_path: Path, before: str, after: str, problem: str
) -> None:
    # Given a custom rule with one wrong or missing example
    config = 'custom-rules = "rules"\n' + _NO_CAST.replace("no-cast", "one-reader")
    assert before in _ONE_READER
    rule = _ONE_READER.replace(before, after)
    helper = 'READER = "h5py.File"\n'
    files = {"rules/one_reader.py": rule, "rules/_names.py": helper, "src/app.py": ""}
    _write(tmp_path, config, files)

    # When the rules are tested
    outcome = _netrules(tmp_path, "test")

    # Then the problem is named and the status is 1
    expected = f"one-reader: {problem}\n25 rules tested: 1 problems.\n"
    assert outcome == _Outcome(1, expected, "")


@pytest.mark.parametrize(
    ("config", "message"),
    [
        (_NO_CAST.replace("no-cast", "no-cats"), "unknown rule: no-cats"),
        (_NO_CAST.replace("src", "gone"), "`in` names a path that does not exist: gone"),
        (_NO_CAST + 'except = ["rules"]\n', "`except` is not inside `in`: rules"),
        (_NO_CAST + 'leval = "fail"\n', "unknown key in [[tool.netrules.apply]]: leval"),
        (_NO_CAST + 'level = "warn"\n', 'level must be "fail" or "review"; got \'warn\''),
        (
            'custom-rules = "rules"\n' + _NO_CAST,
            "no block applies these custom rules: one-reader",
        ),
        (_NO_CAST.replace("src", "../src"), "`in` must stay inside the project: ../src"),
        (_NO_CAST.replace("src", "links"), "links/dangling.py cannot be read"),
        (
            'custom-rules = "hyphen"\n' + _NO_CAST,
            "hyphen/my-rule.py must have a name Python can import, such as no_cast.py",
        ),
        (_NO_CAST.replace("src", "docs"), "a block covers no Python files: in docs"),
        (
            'custom-rules = "shared"\n' + _NO_CAST,
            "custom rule has the name of a shared rule: no-cast",
        ),
        (_NO_CAST.replace('"src"', '"src", "broken.py"'), "broken.py is not valid Python"),
    ],
)
def test_a_setup_mistake_stops_the_check_with_its_own_status(
    tmp_path: Path, config: str, message: str
) -> None:
    # Given a project whose config or source cannot be used
    files = {"src/app.py": "", "rules/one_reader.py": _ONE_READER, "broken.py": "def\n"}
    files |= {"docs/notes.md": "", "shared/no_cast.py": "", "hyphen/my-rule.py": ""}
    _write(tmp_path, config, files)
    (tmp_path / "links").mkdir()
    (tmp_path / "links/dangling.py").symlink_to("gone.py")

    # When the project is checked
    outcome = _netrules(tmp_path, "check")

    # Then the mistake is named, no result is printed, and the status is 2
    assert message in outcome.err
    assert outcome.err.startswith("netrules: ")
    assert (outcome.status, outcome.out) == (2, "")


def test_explain_shows_the_reason_the_fix_and_the_examples(tmp_path: Path) -> None:
    # Given a project that uses netrules
    _write(tmp_path, _NO_CAST, {"src/app.py": ""})

    # When a rule is explained
    outcome = _netrules(tmp_path, "explain", "no-hasattr")

    # Then its whole entry is printed
    expected = """no-hasattr

Why: Probing for an attribute hides which types the code accepts.
Instead: Name the accepted types, and use isinstance or a Protocol.

Bad:
    if hasattr(source, "read"):
        source.read()

Good:
    if isinstance(source, Reader):
        source.read()
"""
    assert outcome == _Outcome(0, expected, "")


def test_explain_without_a_rule_lists_every_rule(tmp_path: Path) -> None:
    # Given a project that uses netrules
    _write(tmp_path, _NO_CAST, {"src/app.py": ""})

    # When explain is run with no rule
    outcome = _netrules(tmp_path, "explain")

    # Then there is one line for each rule file, with its reason
    files = (_ROOT / "src/netrules/rules").glob("[!_]*.py")
    names = [line.partition(": ")[0] for line in outcome.out.splitlines()]
    assert names == sorted(path.stem.replace("_", "-") for path in files)
    assert "no-cast: A cast does not check the value at runtime.\n" in outcome.out


# allow[no-varargs]: command-line words read best as separate arguments
def _netrules(project: Path, *words: str) -> _Outcome:
    done = subprocess.run(
        [sys.executable, "-m", "netrules.cli", *words],
        cwd=project,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    return _Outcome(done.returncode, done.stdout, done.stderr)


def _findings(outcome: _Outcome) -> list[str]:
    """The printed findings, without the summary lines below them."""

    lines = outcome.out.splitlines()
    return [line for line in lines if line.startswith("src/")]


def _write(project: Path, config: str, files: Mapping[str, str]) -> None:
    (project / "pyproject.toml").write_text(f"[tool.netrules]\n{config}", encoding="utf-8")
    for name, text in files.items():
        (project / name).parent.mkdir(parents=True, exist_ok=True)
        (project / name).write_text(text, encoding="utf-8")
