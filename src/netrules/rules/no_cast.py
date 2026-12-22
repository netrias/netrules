from netrules import FileRule, uses

RULE = FileRule(
    why="A cast does not check the value at runtime.",
    instead="Parse the value where it enters the program, so its type is proved.",
    bad=("from typing import cast\n\nname = cast(str, value)\n",),
    good=("if not isinstance(value, str):\n    raise TypeError\nname = value\n",),
    check=uses("typing.cast", "typing_extensions.cast"),
)
