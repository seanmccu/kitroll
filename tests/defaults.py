"""A stand-in for macOS's defaults, for the tests, for plutil, which kitroll has read and write Apple's XML, and for
killall. The settings are in files in a throwaway home folder, where macOS has them, so that they stay from one command
to the next, and so does the list of what was restarted."""

import base64
import os
import plistlib
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from kitroll.runner import Completed

# In place of Apple's XML. Python can't read all of that, so kitroll may not try
XML = b"only plutil can read this\n"
PROGRAMS = ("defaults", "plutil", "killall")


def to_xml(settings: Mapping[str, object]) -> bytes:
    return XML + base64.encodebytes(plistlib.dumps(dict(settings), fmt=plistlib.FMT_BINARY))


def from_xml(xml: bytes) -> dict[str, Any]:
    assert xml.startswith(XML), "it isn't what plutil or defaults printed"
    settings: dict[str, Any] = plistlib.loads(base64.decodebytes(xml.removeprefix(XML)))
    return settings


class Defaults:
    def __init__(self, home: Path) -> None:
        self._library, self._restarts = home / "Library", home / ".restarts"

    @property
    def restarted(self) -> list[str]:
        """Every process that was stopped, for macOS to start again."""
        return self._restarts.read_text(encoding="utf-8").splitlines() if self._restarts.exists() else []

    def here(self, domain: str, *, this_mac_only: bool = False) -> dict[str, Any]:
        """The settings of a domain on this Mac. Empty if they can't be read, as with the real one."""
        path = self._path(domain, this_mac_only)
        settings: dict[str, Any] = plistlib.loads(path.read_bytes()) if os.access(path, os.R_OK) else {}
        return settings

    def set(self, domain: str, settings: Mapping[str, object], *, this_mac_only: bool = False) -> None:
        """Make these the only settings of a domain."""
        path = self._path(domain, this_mac_only)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(plistlib.dumps(dict(settings), fmt=plistlib.FMT_BINARY))

    def protect(self, domain: str, *, this_mac_only: bool = False, sandboxed: bool = True) -> None:
        """Give a domain settings that macOS doesn't let kitroll read."""
        library = self._library / "Containers" / domain / "Data/Library" if sandboxed else self._library
        path = library / "Preferences" / ("ByHost" if this_mac_only else f"{domain}.plist")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.mkdir() if this_mac_only else path.touch()
        path.chmod(0)

    def protect_from_changes(self, domain: str) -> None:
        """Let kitroll only read the settings that a domain has."""
        self._path(domain, False).chmod(0o444)

    def unprotect(self, domain: str) -> None:
        """Take away what protect made for a domain that isn't sandboxed."""
        self._path(domain, False).unlink()

    def _path(self, domain: str, this_mac_only: bool) -> Path:
        return (
            self._library / "Preferences" / (f"ByHost/{domain}.MADE-UP.plist" if this_mac_only else f"{domain}.plist")
        )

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
        if args[0] == "plutil":
            _, convert, to, *rest = args
            assert convert == "-convert" and rest == ["-o", "-", "-"], f"kitroll may not run {args}"
            if to == "xml1":
                return Completed(0, to_xml(plistlib.loads(input)), "")
            assert to == "binary1"
            return Completed(0, plistlib.dumps(from_xml(input), fmt=plistlib.FMT_BINARY), "")
        if args[0] == "killall":
            (process,) = args[1:]
            assert not check, "it fails if there is no such process"
            self._restarts.write_text("".join(f"{name}\n" for name in [*self.restarted, process]), encoding="utf-8")
            return Completed(1, b"", "No matching processes belonging to you were found\n")
        this_mac_only = args[1] == "-currentHost"
        what, domain, *rest = args[2 if this_mac_only else 1 :]
        # Nothing else, and above all not a delete, or a write with a value on the command line
        assert args[0] == "defaults" and what in ("export", "import") and rest == ["-"], f"kitroll may not run {args}"
        here = self.here(domain, this_mac_only=this_mac_only)
        if what == "export":
            return Completed(0, to_xml(here), "")
        # What has "broken" in its name can't be written. The real one can fail like this too, without an error
        if "broken" not in domain:
            self.set(domain, here | plistlib.loads(input), this_mac_only=this_mac_only)
        return Completed(0, b"", "")
