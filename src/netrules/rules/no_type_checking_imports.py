from netrules import FileRule, uses

RULE = FileRule(
    why="An import that only the type checker sees usually hides a circular dependency.",
    instead="Restructure the modules to remove the cycle, then import normally.",
    bad=("import typing\n\nif typing.TYPE_CHECKING:\n    from app.runs import Run\n",),
    good=("from app.runs import Run\n",),
    check=uses("typing.TYPE_CHECKING", "typing_extensions.TYPE_CHECKING"),
)
