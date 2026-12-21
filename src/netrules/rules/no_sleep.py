from netrules import FileRule, uses

RULE = FileRule(
    why="A fixed wait is slow when it is too long, and flaky when it is too short.",
    instead="Wait for the condition itself, or control the clock.",
    bad=("import time\n\ntime.sleep(1)\n",),
    good=("ready.wait(timeout=5)\n",),
    check=uses("asyncio.sleep", "time.sleep"),
)
