from netrules import FileRule, uses

RULE = FileRule(
    why="A setting read deep in the code is hard to find, check, and test.",
    instead="Read it once in the settings code, and pass the value in.",
    bad=('import os\n\nbucket = os.environ.get("BUCKET")\n',),
    good=("def upload(bucket: str) -> None: ...\n",),
    check=uses("os.environ", "os.getenv"),
)
