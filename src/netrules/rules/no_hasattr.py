from netrules import FileRule, uses

RULE = FileRule(
    why="Probing for an attribute hides which types the code accepts.",
    instead="Name the accepted types, and use isinstance or a Protocol.",
    bad=('if hasattr(source, "read"):\n    source.read()\n',),
    good=("if isinstance(source, Reader):\n    source.read()\n",),
    check=uses("hasattr"),
)
