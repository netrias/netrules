# netrules

Read `README.md` first; it explains the design and how to add a rule.

- Keep it small. Add no runtime dependency, cache, or plugin system.
- A rule says what is wrong. Only a project's config says where, so a rule never names a directory.
- Prove a rule with its `bad` and `good` examples. Test the command's behavior in `tests/`.
- Before you commit, run:
  `uv run ruff format . && uv run ruff check . && uv run basedpyright && uv run pytest && uv run netrules check`
