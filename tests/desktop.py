"""A stand-in for osascript, for the tests: it says which apps run on a Mac."""

import json
import plistlib
from collections.abc import Sequence
from pathlib import Path

from kitroll import running
from kitroll.runner import CommandFailed, Completed


class Desktop:
    def __init__(self) -> None:
        self.running: list[Path] = []  # the app of each one that runs
        self.fails = False

    def run(self, args: Sequence[str], *, input: bytes, timeout: float | None) -> Completed:
        # Nothing else, and above all not a script that quits or starts an app
        assert args == ["osascript", "-l", "JavaScript", "-"] and input.decode() == running.LIST
        assert timeout, "without one, kitroll could wait forever"
        if self.fails:
            raise CommandFailed("osascript", "exit 1", "made-up-output")
        return Completed(0, json.dumps([(_identifier(path), str(path)) for path in self.running]).encode(), "")


def _identifier(path: Path) -> str:
    return str(plistlib.loads((path / "Contents/Info.plist").read_bytes())["CFBundleIdentifier"])
