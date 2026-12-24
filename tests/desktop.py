"""A stand-in for the apps that run on a Mac, for the tests, and for the programs that show, quit and start them:
osascript, open and ps. Its time only passes when kitroll waits."""

import json
import os
import plistlib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from kitroll import running
from kitroll.errors import KitrollError
from kitroll.runner import Completed

PROGRAMS = ("env", "osascript", "ps")
# How kitroll was started, from its shell on: over SSH, and in no app
SHELL, SSH = 501, {501: (400, "-zsh"), 400: (1, "/usr/sbin/sshd"), 1: (0, "/sbin/launchd")}


@dataclass
class Copy:
    """An app that runs."""

    process: int
    identifier: str
    path: Path
    gone_at: float | None = None  # when it's gone, after it was asked to quit


class Desktop:
    def __init__(self) -> None:
        self.now = 0.0
        self.copies: list[Copy] = []
        self.started: list[Path] = []  # by kitroll, and each time that it tried
        self.processes = dict(SSH)  # each with its parent and its program
        self.quits_after: dict[Path, float | None] = {}  # seconds. None is an app that asks something, and waits
        self.comes_back: set[Path] = set()  # what something starts again as soon as it's gone
        self.refuses: dict[Path, int] = {}  # how many times an app can't be started
        self.crashes: set[Path] = set()  # what is gone a moment after it was started
        self.breaks_after_quit = False  # whether osascript fails once an app was asked to quit
        self.while_waiting: Callable[[], object] = lambda: None
        self._broken = False
        self._last = 1000  # the newest process

    def start(self, path: Path) -> Copy:
        """Start an app that is on the disk, also if it runs already."""
        identifier = plistlib.loads((path / "Contents/Info.plist").read_bytes())["CFBundleIdentifier"]
        self._last += 1
        copy = Copy(self._last, identifier, path)
        self.copies.append(copy)
        self.processes[copy.process] = (1, f"{path}/Contents/MacOS/{path.stem}")
        return copy

    @property
    def running(self) -> list[Path]:
        """Where each app runs from that isn't gone yet."""
        for copy in [copy for copy in self.copies if copy.gone_at is not None and copy.gone_at <= self.now]:
            self.copies.remove(copy)
            if copy.path in self.comes_back:
                self.start(copy.path)
        return [copy.path for copy in self.copies]

    # In place of the module time

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds
        self.while_waiting()

    # In place of the programs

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
        assert timeout is not None, "without one, it stops when the connection drops"
        match list(args):
            case ["ps", "-axo", "pid=,ppid=,comm="]:
                processes = {**self.processes, os.getpid(): (SHELL, "python")}
                lines = [f"{process:>5} {parent:>5} {program}\n" for process, (parent, program) in processes.items()]
                return Completed(0, "".join(lines).encode(), "")
            case ["osascript", "-l", "JavaScript", "-", *processes]:
                return self._osascript(input.decode(), [int(process) for process in processes])
            case ["env", "-i", "open", "-g", path]:
                return self._open(Path(path))
        raise AssertionError(f"kitroll may not run {args}")

    def _osascript(self, script: str, processes: Sequence[int]) -> Completed:
        if self._broken:
            raise KitrollError("osascript failed (exit 1)")
        here = self.running
        if script == running.LIST:
            assert not processes and len(here) == len(self.copies)
            return Completed(0, json.dumps([self._shown(copy) for copy in self.copies]).encode(), "")
        assert script == running.QUIT and processes
        for copy in self.copies:
            after = self.quits_after.get(copy.path, 0.0)
            if copy.process in processes and after is not None:
                copy.gone_at = self.now + after
        self._broken = self.breaks_after_quit
        return Completed(0, b"\n", "")

    @staticmethod
    def _shown(copy: Copy) -> dict[str, object]:
        return {"process": copy.process, "identifier": copy.identifier, "path": str(copy.path)}

    def _open(self, path: Path) -> Completed:
        self.started.append(path)
        self.refuses[path] = self.refuses.get(path, 0) - 1
        if self.refuses[path] >= 0:
            return Completed(1, b"", f"The application {path} cannot be opened for an unexpected reason\n")
        if path not in self.running:
            copy = self.start(path)
            if path in self.crashes:
                copy.gone_at = self.now + 0.1
        return Completed(0, b"", "")
