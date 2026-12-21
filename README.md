# netrules

A small, fast Python checker for our own engineering rules. Ruff, basedpyright, and import-linter
check what most projects share. Netrules checks what we decided, in the directories we choose.

It has no runtime dependencies, and checks 587 files in about 0.25 seconds.

## Use it

Add blocks to `pyproject.toml`. Each block says: in these directories, apply these rules.

```toml
[tool.netrules]
custom-rules = "tools/netrules"   # optional: a folder of this project's own rules

[[tool.netrules.apply]]
in = ["src"]
rules = ["no-varargs", "frozen-mutable-field"]

[[tool.netrules.apply]]
in = ["src"]
except = ["src/adapters"]
rules = ["no-cast"]

[[tool.netrules.apply]]
in = ["src/domain"]
rules = ["domain-defines-types-only"]   # a custom rule
level = "review"                        # print it, but do not fail
```

- Nothing runs unless a block lists it.
- Blocks only add rules. If two blocks give one rule different levels, `fail` wins.
- `in` and `except` take directories or files. A directory includes everything below it.
- A mistake in the config is an error: an unknown rule, a missing path, a block that covers no Python
  files, or a custom rule that no block applies.

Then run, from the project root:

| Command | What it does |
|---|---|
| `netrules check` | Check the project. |
| `netrules explain` | List every rule. |
| `netrules explain no-cast` | Show one rule's reason, fix, and examples. |
| `netrules test` | Prove every rule, shared and custom, with its own examples. |

The status is 0 when nothing fails, 1 when something does, and 2 when the setup is wrong or a
rule crashes.

## Make one exception

Put the comment at the end of the statement, or alone above it:

```python
client = cast(S3Client, made)  # allow[no-cast]: boto3 builds its methods at runtime
```

- The comment covers its whole statement, so it still works after a formatter wraps the line. If the
  statement has a body, such as a function or an `if`, it covers only the lines before the body.
- On a line in the middle of a statement, it covers only that line.
- The reason is required. When nothing there breaks the rule, netrules asks you to delete it.
- One comment can name several rules: `# allow[no-cast, no-sleep]: reason`.

## Add a rule

Add one file. The file name is the rule name: `one_hdf5_reader.py` is `one-hdf5-reader`. Put it in
your project's `custom-rules` folder, or in `src/netrules/rules/` here if other projects need it.
Then list it in a block.

```python
from netrules import FileRule, uses

RULE = FileRule(
    why="One reader applies the size limits.",
    instead="Call read_hdf5_description.",
    bad=("import h5py\n\nh5py.File('x')\n",),
    good=("read_hdf5_description(path)\n",),
    check=uses("h5py.File"),
)
```

Each `bad` example must give exactly one finding, and each `good` example none. The examples are the
rule's documentation and its test.

`uses` covers "this name is not allowed here". For anything else, write a function that takes a
`SourceFile` and yields the syntax nodes to report. It is ordinary Python, so it can check anything:

- `file.nodes(ast.Call)` gives every node of a type, without walking the file again.
- `file.name_of(node)` gives the full name, following imports: `typing.cast` for an imported `cast`.
- `file.tree`, `file.text`, `file.path`, and `file.comments` give the rest.

If a rule must compare files, use `ProjectRule`. Its check takes a `Project` holding every covered
file and yields a `Place(file, node)`. Its examples map file paths to text. `in` decides which
findings are reported, not which files the rule can read. A project rule needs every file parsed
in one process, so the first one adds about 0.25 seconds to a project of 587 files.

A file whose name starts with `_` is a helper. Import it with `from ._helpers import ...`.

Checking a project runs its custom rules, so treat them like its tests: do not run ones you do not
trust.

## Limits

- Only `.py` files are checked, not `.pyi` files or notebooks.
- `name_of` follows imports, not assignments. After `c = typing.cast`, it does not know `c`.
- A relative import keeps its dots, so `uses("app.runs.Run")` does not match `from .runs import Run`.
- `uses` finds a dotted name only when the file imports its first part.

## Where things are

| File | Its job |
|---|---|
| `config.py` | Read the blocks and decide which rules cover a file. |
| `load.py` | Find and load rule files. |
| `source.py` | Parse a file once and answer questions about it. |
| `rule.py` | Define what a rule is. |
| `run.py` | Run the rules, in parallel for larger projects. |
| `allow.py` | Read exception comments. |
| `examples.py` | Prove rules with their examples. |
| `cli.py` | The command. |
| `rules/` | The shared rules. |

[pyward](https://github.com/EvanOman/pyward) gave us the idea and several of the rules. No code is
copied from it. Three rules come from [Architecture Patterns with Python](https://www.cosmicpython.com/).
