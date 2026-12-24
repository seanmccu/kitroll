"""A stand-in for Homebrew, for the tests: it says what a Mac has, and installs by writing it down. The home folder
has the list, so that it stays from one command to the next."""

from collections.abc import Mapping, Sequence
from pathlib import Path

from kitroll.runner import CommandFailed, Completed, NotInstalled

DUMP = ["bundle", "dump", "--no-describe", "--file=-"]
INSTALL = ["bundle", "check", "--install", "--no-upgrade", "--file=-"]


class Brew:
    def __init__(self, home: Path) -> None:
        self._list, self._installs = home / ".brew", home / ".brew-installs"
        self.installed = True  # Homebrew itself
        self.prints = ""  # what an install says about what it can't install

    @property
    def here(self) -> list[str]:
        """The lines of what this Mac has."""
        return self._list.read_text(encoding="utf-8").splitlines() if self._list.exists() else []

    @here.setter
    def here(self, lines: Sequence[str]) -> None:
        self._list.write_text("".join(f"{line}\n" for line in lines), encoding="utf-8")

    @property
    def asked(self) -> list[str]:
        """Every line that it was asked to install."""
        return self._installs.read_text(encoding="utf-8").splitlines() if self._installs.exists() else []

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
        if not self.installed:
            raise NotInstalled("brew isn't installed, or isn't on the PATH")
        if args[1:] == DUMP:
            assert env == {"HOMEBREW_NO_AUTO_UPDATE": "1"}, "or status uses the network"
            return Completed(0, "\n".join([*self.here, ""]).encode(), "")
        # Nothing else, and above all not an install that Homebrew can be set to clean up after
        assert args[1:] == INSTALL, f"kitroll may not run {args}"
        lines = input.decode().splitlines()
        self._installs.write_text("".join(f"{line}\n" for line in [*self.asked, *lines]), encoding="utf-8")
        # What has "broken" in its name can't be installed
        broken = [line for line in lines if "broken" in line]
        self.here = sorted({*self.here, *lines} - set(broken))
        if broken and check:
            raise CommandFailed("brew", "exit 1")
        return Completed(1 if broken else 0, b"", self.prints)
