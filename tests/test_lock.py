"""One kitroll at a time, tested with a second process that holds the lock."""

import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from kitroll.home import Home
from kitroll.lock import hold

# Holds the lock until it gets a line, and says that it is done just before it lets go
FIRST = """
import sys, time
from pathlib import Path
from kitroll.lock import hold

with hold(Path(sys.argv[1])):
    print("held", flush=True)
    sys.stdin.readline()
    time.sleep(0.5)
    Path(sys.argv[2]).touch()
"""


@contextmanager
def another_kitroll(lock: Path, done: Path) -> Iterator["subprocess.Popen[str]"]:
    """Another process, from when it has the lock."""
    args = [sys.executable, "-c", FIRST, str(lock), str(done)]
    with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as process:
        try:
            assert process.stdout is not None and process.stdout.readline() == "held\n"
            yield process
        finally:
            process.kill()


def still_locked() -> None:
    raise AssertionError("still locked")


def test_a_second_kitroll_waits_until_the_first_is_done(home: Home, tmp_path: Path) -> None:
    done = tmp_path / "done"
    waited = []
    with another_kitroll(home.lock, done) as first:

        def waiting() -> None:
            waited.append(done.exists())
            assert first.stdin is not None
            first.stdin.write("\n")
            first.stdin.flush()

        with hold(home.lock, waiting):
            assert done.exists()
    assert waited == [False]  # told once, while the first one still had it


def test_it_is_free_after_a_crash(home: Home, tmp_path: Path) -> None:
    with another_kitroll(home.lock, tmp_path / "done") as first:
        first.kill()
        first.wait()
        with hold(home.lock, still_locked):
            pass


def test_it_is_free_after_an_error(home: Home) -> None:
    with pytest.raises(KeyError), hold(home.lock):
        raise KeyError
    with hold(home.lock, still_locked):
        pass


def test_it_makes_the_home_folder_for_the_user_only(home: Home) -> None:
    assert not home.root.exists()
    with hold(home.lock):
        assert home.lock == home.root / "lock" and home.lock.is_file()
    assert home.root.stat().st_mode & 0o777 == 0o700
