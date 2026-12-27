"""Running programs, such as defaults, brew and git. Everything that runs one goes through a Runner: it writes the log's
line, and tests pass a fake instead, so that they never change the Mac they run on."""

import logging
import os
import shlex
import signal
import subprocess
import time
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from kitroll.errors import KitrollError

SHOWN = 1000  # how many characters of a command the log and an error show
LAST_LINES = 10  # how much of what a failed program printed goes on the screen
STOP_SECONDS = 2  # how long a program that is told to stop may take to clean up

_log = logging.getLogger(__name__)


class Hidden(str):
    """An argument that is private, such as the value of a setting: Hidden("45"). The program gets it as it is, and ***
    stands in its place in the log and in every error. It is the whole argument that has to be Hidden: a text made with
    one isn't."""


@dataclass(frozen=True)
class Completed:
    returncode: int
    stdout: bytes  # as the program wrote it: it can be a property list or a file
    stderr: str


class CommandFailed(KitrollError):
    """A program ended with an error, or took too long."""

    def __init__(self, shown: str, why: str, output: str = "") -> None:
        tail = "\n".join(output.strip().splitlines()[-LAST_LINES:])
        super().__init__(f"{shown} failed ({why})", unlogged=f":\n{tail}" if tail else "")


class TimedOut(CommandFailed):
    """A program took too long, and was stopped."""


class NotInstalled(KitrollError):
    """There is no such program on this Mac."""


class Runner(Protocol):
    def run(
        self,
        args: Sequence[str],
        *,
        input: bytes = b"",
        env: Mapping[str, str] | None = None,
        cwd: Path | None = None,
        timeout: float | None = None,
        check: bool = True,
    ) -> Completed:
        """Run a program and return what it printed. env adds to kitroll's own environment. With check, an exit code
        other than 0 raises CommandFailed.

        A program that takes longer than timeout seconds is stopped, with every program it started, and raises
        TimedOut, also without check. One with a timeout also has no terminal, so it can't wait there for a password.

        An argument that is private has to be Hidden. input, env and the output are never logged."""
        ...


class TerminalRunner(Runner, Protocol):
    """One that a command has, and that no part gets: a part never has something for the user to do."""

    def hand_over(self, args: Sequence[str]) -> int:
        """Run a program that has the terminal until it ends, such as an editor. Returns its exit code."""
        ...


class SubprocessRunner:
    """The real one."""

    def run(
        self,
        args: Sequence[str],
        *,
        input: bytes = b"",
        env: Mapping[str, str] | None = None,
        cwd: Path | None = None,
        timeout: float | None = None,
        check: bool = True,
    ) -> Completed:
        shown = _shown(args)
        started = time.monotonic()
        try:
            # Always with an input, if an empty one: a program that reads kitroll's own would wait for an answer to a
            # question nobody sees
            done = _run(args, input, {**os.environ, **(env or {})}, cwd, timeout)
        except subprocess.TimeoutExpired:
            _ran(shown, "timed out", started)
            # from None: the text of TimeoutExpired has the arguments as they are
            raise TimedOut(shown, f"no answer after {timeout:g} s") from None
        except OSError as e:
            if isinstance(e, FileNotFoundError) and e.filename == args[0]:  # else it is cwd that isn't there
                _ran(shown, "not found", started)
                raise NotInstalled(f"{args[0]} isn't installed, or isn't on the PATH") from None
            _ran(shown, "can't be run", started)
            raise CommandFailed(shown, e.strerror or type(e).__name__) from None
        _ran(shown, f"exit {done.returncode}", started)
        stderr = done.stderr.decode("utf-8", "replace")
        if check and done.returncode != 0:
            raise CommandFailed(
                shown, f"exit {done.returncode}", stderr.strip() or done.stdout.decode("utf-8", "replace")
            )
        return Completed(done.returncode, done.stdout, stderr)

    def hand_over(self, args: Sequence[str]) -> int:
        shown, started = _shown(args), time.monotonic()
        # What it prints goes where errors do, which is the terminal: kitroll's own output can go to a file.
        # Ctrl+C is for the program. And if the connection drops, it ends by that, and kitroll can clean up after it
        with subprocess.Popen(args, stdout=2) as process:
            try:
                with _ignored(signal.SIGINT, signal.SIGHUP):
                    code = process.wait()
            except BaseException:  # kitroll was told to stop, and the program wasn't
                process.terminate()
                raise
        _ran(shown, f"exit {code}", started)
        return code


@contextmanager
def _ignored(*signals: signal.Signals) -> Iterator[None]:
    """For kitroll only. A program that starts in here would ignore them too, so it has to run already.

    After an error they stay ignored: kitroll was stopped, and nothing may stop its cleanup (cli.py)."""
    before = {each: signal.signal(each, signal.SIG_IGN) for each in signals}
    yield
    for each, handler in before.items():
        signal.signal(each, handler)


def _run(
    args: Sequence[str], input: bytes, env: Mapping[str, str], cwd: Path | None, timeout: float | None
) -> "subprocess.CompletedProcess[bytes]":
    """What subprocess.run does. But that stops only the program itself after the timeout, and git leaves the network
    to another one, which would keep running."""
    if timeout is None:
        return subprocess.run(args, input=input, capture_output=True, env=env, cwd=cwd)
    pipe = subprocess.PIPE
    # A session of its own has no terminal, and is a group of programs that can be stopped together
    with subprocess.Popen(
        args, stdin=pipe, stdout=pipe, stderr=pipe, env=env, cwd=cwd, start_new_session=True
    ) as process:
        try:
            stdout, stderr = process.communicate(input, timeout)
        except BaseException:  # Ctrl+C too, which a program outside the terminal's session doesn't get
            _stop(process)
            raise
    return subprocess.CompletedProcess(args, process.returncode, stdout, stderr)


def _stop(process: "subprocess.Popen[bytes]") -> None:
    """Stop a program and what it started. It is asked first: git then takes away its lock files and a half clone."""
    for how in (signal.SIGTERM, signal.SIGKILL):
        with suppress(ProcessLookupError, PermissionError):  # they are all gone. A Mac says so with the second one
            os.killpg(process.pid, how)
        with suppress(subprocess.TimeoutExpired):
            process.wait(STOP_SECONDS)


def _shown(args: Sequence[str]) -> str:
    """The command on one line, as a shell takes it."""
    line = " ".join(" ".join("***" if isinstance(arg, Hidden) else shlex.quote(arg) for arg in args).split())
    return line if len(line) <= SHOWN else f"{line[:SHOWN]}..."


def _ran(shown: str, result: str, started: float) -> None:
    _log.debug(f"ran {shown}: {result} after {time.monotonic() - started:.1f} s")
