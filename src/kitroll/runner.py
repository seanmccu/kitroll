"""Running programs, such as defaults, brew and git. Everything that runs one goes through a Runner: it writes the log's
line, and tests pass a fake instead, so that they never change the Mac they run on."""

import logging
import os
import shlex
import subprocess
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from kitroll.errors import KitrollError

SHOWN = 1000  # how many characters of a command the log and an error show
LAST_LINES = 10  # how much of what a failed program printed goes on the screen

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

        An argument that is private has to be Hidden. input, env and the output are never logged."""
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
            done = subprocess.run(
                args, input=input, capture_output=True, env={**os.environ, **(env or {})}, cwd=cwd, timeout=timeout
            )
        except subprocess.TimeoutExpired:
            _ran(shown, "timed out", started)
            # from None: the text of TimeoutExpired has the arguments as they are
            raise CommandFailed(shown, f"no answer after {timeout:g} s") from None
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


def _shown(args: Sequence[str]) -> str:
    """The command on one line, as a shell takes it."""
    line = " ".join(" ".join("***" if isinstance(arg, Hidden) else shlex.quote(arg) for arg in args).split())
    return line if len(line) <= SHOWN else f"{line[:SHOWN]}..."


def _ran(shown: str, result: str, started: float) -> None:
    _log.debug(f"ran {shown}: {result} after {time.monotonic() - started:.1f} s")
