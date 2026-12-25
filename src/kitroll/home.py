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
    def repo(self) -> Path:
        """The clone of the settings repo. A Mac that has one is set up."""
        return self.root / "repo"

    @property
    def draft(self) -> Path:
        """The clone while add-mac or restore-mac works on it. It becomes repo as the last step."""
        return self.root / "repo.new"

    @property
    def waiting(self) -> Path:
        """What still waits for an apply (waiting.py)."""
        return self.root / "waiting.json"

    @property
    def approved(self) -> Path:
        """Which commands from kitroll.toml may run on this Mac (approved.py)."""
        return self.root / "approved.json"

    @property
    def backup(self) -> Path:
        """What each apply replaced on this Mac, in a folder for each."""
        return self.root / "backup"

    @property
    def lock(self) -> Path:
        """What keeps two runs from overlapping (lock.py)."""
        return self.root / "lock"


def find(environ: Mapping[str, str]) -> Home:
    named = environ.get(VARIABLE)
    return Home(Path(named).absolute() if named else Path.home() / ".kitroll")
