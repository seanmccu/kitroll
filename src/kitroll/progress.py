"""Shows in a terminal what kitroll is doing, so that it doesn't look like it hangs: one line that changes, and that is
gone once the work is done."""

import contextlib
import os
import threading
import time
from collections.abc import Iterator
from typing import TextIO

# Work that is done sooner shows nothing
DELAY_SECONDS = 1.0
REDRAW_SECONDS = 0.2
# For a terminal that doesn't say how wide it is
WIDTH = 80


class Progress:
    """The line, for one command.

    It is only there inside show(). Whoever prints in there does that inside hidden(), or the two mix."""

    def __init__(self, terminal: TextIO | None) -> None:
        """Without a terminal, it shows nothing."""
        self._terminal = terminal
        self._start = 0.0
        self._step = ""
        self._still = False
        self._drawn = ""
        # One thread keeps the time going while another works and prints. hidden() can be used inside hidden().
        self._lock = threading.RLock()

    @contextlib.contextmanager
    def show(self, step: str, *, still: bool = False) -> Iterator[None]:
        """Show the line until the work inside is done, starting with this step. Its time counts from here, so that it
        never has the time that the user took to answer a question before.

        With still, the line is drawn once and has no time. That is for work in which a program may ask for a password:
        a line that is drawn again would go over that question."""
        if self._terminal is None:
            yield
            return
        done = threading.Event()
        clock = threading.Thread(target=self._keep_drawing, args=(done,), daemon=True)
        self._start = time.monotonic()
        self._still = still
        self.step(step)
        clock.start()
        try:
            yield
        finally:
            done.set()
            clock.join()
            self._draw("")

    def step(self, step: str) -> None:
        """Say what is done from now on."""
        with self._lock:
            self._step = step
            if self._seconds() >= DELAY_SECONDS:
                self._draw(self._line())

    @contextlib.contextmanager
    def hidden(self) -> Iterator[None]:
        """Take the line away while something else is printed."""
        with self._lock:
            self._draw("")
            yield

    def _keep_drawing(self, done: threading.Event) -> None:
        wait = DELAY_SECONDS
        while not done.wait(wait):
            with self._lock:
                self._draw(self._line())
            if self._still:
                return
            wait = REDRAW_SECONDS

    def _seconds(self) -> float:
        return time.monotonic() - self._start

    def _line(self) -> str:
        return f"kitroll: {self._step}... " + ("" if self._still else duration(self._seconds()))

    def _draw(self, line: str) -> None:
        if self._terminal is None:
            return
        # A line that fills the last column can wrap, and then the next one doesn't cover it
        line = line[: _width(self._terminal) - 1]
        if line == self._drawn:
            return
        blank = " " * (len(self._drawn) - len(line))  # covers what is left of a longer line
        with contextlib.suppress(OSError):  # a terminal that is gone is no reason to stop the work
            self._terminal.write(f"\r{line}{blank}" if line else f"\r{blank}\r")
            self._terminal.flush()
        self._drawn = line


def duration(seconds: float) -> str:
    minutes, rest = divmod(int(seconds), 60)
    return f"{minutes}m {rest}s" if minutes else f"{rest}s"


def _width(terminal: TextIO) -> int:
    try:
        return os.get_terminal_size(terminal.fileno()).columns or WIDTH
    except OSError:
        return WIDTH
