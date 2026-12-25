"""A stand-in for the programs that say what an administrator set on a Mac, and which system extensions it has, for the
tests. The home folder has what they print, so that it stays from one command to the next. Of what kitroll saves, two
settings aren't at their default: the Mac never sleeps, and Remote Login is on. It has no system extension."""

import json
from collections.abc import Mapping, Sequence
from pathlib import Path

from kitroll.runner import Completed

NAME = "scutil --get ComputerName"
FIREWALL = "/usr/libexec/ApplicationFirewall/socketfilterfw --getglobalstate"
POWER = "pmset -g custom"
SERVICES = "launchctl print-disabled system"
EXTENSIONS = "systemextensionsctl list"


def services(*lines: str) -> str:
    """What launchctl prints, with these lines about services."""
    return "".join(f"{line}\n" for line in ["", "\tdisabled services = {", *(f"\t\t{line}" for line in lines), "\t}"])


# As macOS 27.2.1 prints it, but for the services of others
PRINTS = {
    NAME: "Someone’s Mac Pro (2)\n",
    FIREWALL: "Firewall is disabled. (State = 0)\n",
    POWER: "AC Power:\n Sleep On Power Button 1\n standby 0\n displaysleep         10\n sleep                0\n",
    SERVICES: services('"com.apple.ftpd" => disabled', '"com.openssh.sshd" => enabled'),
    EXTENSIONS: "0 extension(s)\n",
}


class System:
    def __init__(self, home: Path) -> None:
        self._file = home / ".system.json"

    @property
    def prints(self) -> dict[str, str]:
        """What each command prints."""
        return PRINTS | (json.loads(self._file.read_text(encoding="utf-8")) if self._file.exists() else {})

    def set(self, command: str, printed: str) -> None:
        self._file.write_text(json.dumps(self.prints | {command: printed}), encoding="utf-8")

    def knows(self, args: Sequence[str]) -> bool:
        return " ".join(args) in PRINTS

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
        # Nothing else, and above all nothing that sets one
        assert self.knows(args), f"kitroll may not run {args}"
        return Completed(0, self.prints[" ".join(args)].encode(), "")
