"""Where kitroll keeps its own files on this Mac: ~/.kitroll, or the folder that KITROLL_HOME names."""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

VARIABLE = "KITROLL_HOME"


@dataclass(frozen=True)
class Home:
    """kitroll's home folder. Working out a path in it creates nothing."""

    root: Path

    @property
    def config(self) -> Path:
        """This Mac's settings file. kitroll works without one."""
        return self.root / "config.toml"

    @property
    def logs(self) -> Path:
        """What each run of kitroll did."""
        return self.root / "logs"

    @property
    def lock(self) -> Path:
        """What keeps two runs from overlapping (lock.py)."""
        return self.root / "lock"


def find(environ: Mapping[str, str]) -> Home:
    named = environ.get(VARIABLE)
    return Home(Path(named).absolute() if named else Path.home() / ".kitroll")
