"""kitroll's log: where its lines go, and what never gets in them. A module logs through logging.getLogger(__name__),
and only cli.py starts a RunLog: nothing else adds a handler.

Each run writes a file of its own, since logging doesn't support two processes with one file.

A log can go with a bug report, so it never has the value of a setting, what a program is given on standard input or in
its environment, what it printed, or the text of a config file or of an app's export."""

import logging
import os
import re
import time
import traceback
from contextlib import suppress
from pathlib import Path
from types import TracebackType
from typing import TextIO

FORMAT = "%(asctime)s %(levelname)s %(message)s"  # the time is this Mac's
KEEP = 10  # how many logs of each command stay, with this run's

# A user and a password with a /, # or ? in it, which should have been escaped. A number after the colon is a port
UNESCAPED = r"[^/?#\s:@\[]*:(?!\d+(?:[/?#\s]|$))\S*@"
# What signs in to a host in a URL. In an HTTPS one, a user name alone can be a token
SIGN_IN = re.compile(rf"(?<=://)(?:[^/?#\s]*@|{UNESCAPED})")

LOGGER = logging.getLogger("kitroll")  # every module's logger is below it
# Without a handler, as when the log can't be written, Python prints warnings and errors on standard error
LOGGER.addHandler(logging.NullHandler())


class Formatter(logging.Formatter):
    """Every line of the log goes through this."""

    def __init__(self) -> None:
        super().__init__(FORMAT)

    def format(self, record: logging.LogRecord) -> str:
        return SIGN_IN.sub("***@", super().format(record))

    def formatException(
        self, ei: tuple[type[BaseException], BaseException, TracebackType | None] | tuple[None, None, None]
    ) -> str:
        """Where an error came from, without what it says: that can quote a value, as int() does with a text that isn't
        a number."""
        error = ei[1]
        parts = []
        while error is not None:
            parts.append("".join([*traceback.format_tb(error.__traceback__), type(error).__name__]))
            error = error.__cause__ or (None if error.__suppress_context__ else error.__context__)
        return "\nwhich came from:\n".join(parts)


def _is_new(record: logging.LogRecord) -> bool:
    """Whether the screen doesn't have this line already, because it was printed."""
    return not getattr(record, "printed", False)


class RunLog:
    """The log of one run, from the start of a command to close."""

    def __init__(self, folder: Path, command: str, *, trace: TextIO | None = None) -> None:
        """trace is where the lines are shown too as they happen, if anywhere."""
        self.path: Path | None = None  # the file, unless it can't be written
        self.problem = ""  # why it can't
        self._handlers: list[logging.Handler] = []
        # A disk that fills up while a command runs is no reason to print a traceback for each line
        logging.raiseExceptions = False
        LOGGER.setLevel(logging.DEBUG)
        if trace is not None:
            shown = logging.StreamHandler(trace)
            shown.addFilter(_is_new)
            self._add(shown)
        path = folder / f"{time.strftime('%Y%m%d-%H%M%S')}-{command}-{os.getpid()}.log"
        try:
            # kitroll's home folder too, if this is the first command here. Only the user may look in it
            folder.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            folder.mkdir(mode=0o700, exist_ok=True)
            _remove_old(folder, command)
            self._add(logging.FileHandler(path, encoding="utf-8", errors="backslashreplace"))
        except OSError as e:
            self.problem = f"can't write a log to {path}: {e.strerror or e}"
            return
        self.path = path

    def _add(self, handler: logging.Handler) -> None:
        handler.setFormatter(Formatter())
        LOGGER.addHandler(handler)
        self._handlers.append(handler)

    def close(self) -> None:
        for handler in self._handlers:
            LOGGER.removeHandler(handler)
            with suppress(OSError):
                handler.close()


def _remove_old(folder: Path, command: str) -> None:
    """Delete the command's logs but the newest, before the next one is made: that one can look older, after the clock
    went back. Their names start with their time, which is always as long."""
    logs = sorted(folder.glob(f"{'?' * 15}-{command}-*.log"), reverse=True)
    for path in logs[KEEP - 1 :]:
        with suppress(OSError):  # another run was first
            path.unlink()
