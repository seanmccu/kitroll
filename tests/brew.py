"""A stand-in for Homebrew, for the tests: it says what a Mac has, and installs by writing it down. The home folder
has the list, so that it stays from one command to the next."""

import json
import os
from collections.abc import Mapping, Sequence
from pathlib import Path

from kitroll.runner import CommandFailed, Completed, NotInstalled

DUMP = ["bundle", "dump", "--no-describe", "--file=-"]
TOKEN = "HOMEBREW_GITHUB_API_TOKEN"
INSTALL = ["bundle", "check", "--install", "--no-upgrade", "--file=-"]


class Brew:
    def __init__(self, home: Path) -> None:
        self.home = home
        self._list, self._installs, self._cache = home / ".brew", home / ".brew-installs", home / ".brew-cache"
        self._new_names = home / ".brew-new-names"
        self.taps: dict[str, list[object]] = {}  # the artifacts of casks from other people's taps, by token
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

    def knows(self, **casks: tuple[str, ...]) -> None:
        """Write Homebrew's file of all casks, with these: a token, the name and identifier of its app, and the paths
        that its zap step removes."""
        data = {
            token: {
                "raw_artifacts": [
                    [":app", [f"{name}.app"]],
                    [":uninstall", {":quit": identifier}],
                    [":zap", {":trash": places}],
                ]
            }
            for token, (name, identifier, *places) in casks.items()
        }
        path = self._cache / "api/internal/packages.made_up.jws.json.payload"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{}\n" + json.dumps({"casks": data}), encoding="utf-8")

    def renames(self, old: str, new: str) -> None:
        """Install what the first line says, and list it as the second one from then on. Homebrew's file of all casks
        and formulae says so once something is installed, as on a new Mac: nothing has fetched it before."""
        self._new_names.write_text(json.dumps({old: new}), encoding="utf-8")

    def _write_data(self, new: Mapping[str, str]) -> None:
        tables: dict[str, dict[str, str]] = {"brew": {}, "cask": {}, "mas": {}}
        for old, now in new.items():
            tables[old.split()[0]][old.split('"')[1]] = now.split('"')[1]
        path = self._cache / "api/internal/packages.made_up.jws.json.payload"
        path.parent.mkdir(parents=True, exist_ok=True)
        data = {"casks": {}, "cask_renames": tables["cask"], "formula_renames": tables["brew"]}
        path.write_text("{}\n" + json.dumps(data), encoding="utf-8")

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
        if args[1:] == ["--cache"]:
            return Completed(0, f"{self._cache}\n".encode(), "")
        if args[1:4] == ["info", "--json=v2", "--cask"]:
            casks = [{"full_token": token, "artifacts": self.taps[token]} for token in args[4:]]
            return Completed(0, json.dumps({"casks": casks}).encode(), "")
        # Nothing else, and above all not an install that Homebrew can be set to clean up after
        assert args[1:] == INSTALL, f"kitroll may not run {args}"
        lines = input.decode().splitlines()
        self._installs.write_text("".join(f"{line}\n" for line in [*self.asked, *lines]), encoding="utf-8")
        if "ENV.fetch" in input.decode() and TOKEN not in os.environ:  # then it reads none of the lines
            return Completed(1, b"", f'Error: Invalid Brewfile: key not found: "{TOKEN}"\n')
        # What has "broken" in its name can't be installed
        broken = [line for line in lines if "broken" in line]
        new = json.loads(self._new_names.read_text(encoding="utf-8")) if self._new_names.exists() else {}
        self.here = sorted({*self.here, *(new.get(line, line) for line in lines if line not in broken)})
        if new:
            self._write_data(new)
        if broken and check:
            raise CommandFailed("brew", "exit 1")
        return Completed(1 if broken else 0, b"", self.prints)
