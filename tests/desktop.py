"""A stand-in for osascript and open, for the tests: it says which apps run on a Mac, and what was opened there."""

import json
import plistlib
from collections.abc import Sequence
from pathlib import Path

from kitroll import running
from kitroll.runner import CommandFailed, Completed


class Desktop:
    def __init__(self) -> None:
        self.running: list[Path] = []  # the app of each one that runs
        self.opened: list[str] = []  # the address of each thing that was opened, or the identifier of an app
        self.fails = False

    def run(self, args: Sequence[str], *, input: bytes, timeout: float | None) -> Completed:
        # Nothing else, and above all not a script that quits or starts an app
        assert args == ["osascript", "-l", "JavaScript", "-"] and input.decode() == running.LIST
        assert timeout, "without one, kitroll could wait forever"
        if self.fails:
            raise CommandFailed("osascript", "exit 1", "made-up-output")
        return Completed(0, json.dumps([(_identifier(path), str(path)) for path in self.running]).encode(), "")

    def open(self, args: Sequence[str], *, timeout: float | None) -> Completed:
        # With -u it takes only an address, with -b only an identifier, and with neither also a file
        assert args[0] == "open" and args[1] == ("-u" if ":" in args[2] else "-b") and len(args) == 3
        assert timeout, "without one, kitroll could wait forever"
        if self.fails:
            raise CommandFailed(" ".join(args), "exit 1", "made-up-output")
        self.opened.append(args[2])
        return Completed(0, b"", "")


def _identifier(path: Path) -> str:
    return str(plistlib.loads((path / "Contents/Info.plist").read_bytes())["CFBundleIdentifier"])
