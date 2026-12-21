from netrules import FileRule, uses

_IMPORT_RANDOM = "from random import Random\n\n\n"

RULE = FileRule(
    why="Code that reads the clock or makes random values gives a different result on each run.",
    instead="Take the time or the new ID as a parameter, and let the outer layer make it.",
    bad=(
        "from datetime import UTC, datetime\n\nfinished_at = datetime.now(UTC)\n",
        "import uuid\n\nrun_id = uuid.uuid4()\n",
        "import random\n\nchosen = random.choice(runs)\n",
        "import secrets\n\ntoken = secrets.token_hex(16)\n",
    ),
    good=(
        "from datetime import datetime\n\n\n"
        "def finish(run: Run, at: datetime) -> FinishedRun:\n    return FinishedRun(run, at)\n",
        _IMPORT_RANDOM + "def pick(random: Random, runs: Runs) -> Run:\n"
        "    return random.choice(runs)\n",
    ),
    check=uses(
        "datetime.date.today",
        "datetime.datetime.now",
        "datetime.datetime.today",
        "datetime.datetime.utcnow",
        "os.urandom",
        "random.choice",
        "random.choices",
        "random.gauss",
        "random.getrandbits",
        "random.randbytes",
        "random.randint",
        "random.random",
        "random.randrange",
        "random.sample",
        "random.shuffle",
        "random.uniform",
        "secrets.choice",
        "secrets.randbelow",
        "secrets.randbits",
        "secrets.token_bytes",
        "secrets.token_hex",
        "secrets.token_urlsafe",
        "time.monotonic",
        "time.monotonic_ns",
        "time.perf_counter",
        "time.perf_counter_ns",
        "time.time",
        "time.time_ns",
        "uuid.uuid1",
        "uuid.uuid4",
    ),
)
