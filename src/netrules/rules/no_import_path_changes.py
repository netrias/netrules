from netrules import FileRule, uses

RULE = FileRule(
    why="Changing the import path or the working directory affects the whole process.",
    instead="Install the package, or pass an explicit path.",
    bad=('import sys\n\nsys.path.insert(0, "lib")\n',),
    good=('import subprocess\n\nsubprocess.run(["make"], cwd="lib", timeout=60)\n',),
    check=uses("os.chdir", "sys.path.append", "sys.path.extend", "sys.path.insert"),
)
