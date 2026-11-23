"""
Run the test suite in parallel processes, without extra dependencies.

    python scripts/run_tests_parallel.py              # one process per CPU
    python scripts/run_tests_parallel.py -n 8         # 8 processes
    python scripts/run_tests_parallel.py -n 8 -- tests/test_spa_file.py

Each process runs one shard of the collected tests (SPA_TEST_SHARD=i/n, see
tests/conftest.py), with its own --basetemp so tmp_path directories do not
collide, and without the cache plugin.  Arguments after -- go to pytest.
The exit status is that of the first failing shard (0 when all pass).
"""

import argparse
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parent.parent


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("-n", "--processes", type=int, default=os.cpu_count() or 1)
    parser.add_argument("pytest_args", nargs="*", help="arguments for pytest (after --)")
    args = parser.parse_args(argv)

    count = max(args.processes, 1)
    started = time.monotonic()

    with tempfile.TemporaryDirectory(prefix="spa-tests-") as base:
        shards = []

        for index in range(count):
            env = dict(os.environ, SPA_TEST_SHARD=f"{index}/{count}")
            log = open(Path(base) / f"shard{index}.log", "w+")
            command = [
                sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
                "--basetemp", str(Path(base) / f"tmp{index}"),
                *args.pytest_args,
            ]
            process = subprocess.Popen(command, cwd=REPO_ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
            shards.append((index, process, log))

        status = 0
        totals = {}

        for index, process, log in shards:
            code = process.wait()
            log.seek(0)
            output = log.read()
            log.close()
            summary = output.strip().splitlines()[-1] if output.strip() else "(no output)"

            for number, word in re.findall(r"(\d+) (passed|failed|skipped|errors?|deselected|xfailed|xpassed)", summary):
                totals[word] = totals.get(word, 0) + int(number)

            # Exit code 5: this shard collected no tests (more shards than tests).
            if code not in (0, 5):
                status = status or code
                print(f"--- shard {index}/{count} failed (exit {code}) ---")
                print(output)
            else:
                print(f"shard {index}/{count}: {summary}")

    totals.pop("deselected", None)
    parts = ", ".join(f"{n} {word}" for word, n in totals.items())
    print(f"{count} processes, {time.monotonic() - started:.0f} s: {parts}")

    return status


if __name__ == "__main__":
    sys.exit(main())
