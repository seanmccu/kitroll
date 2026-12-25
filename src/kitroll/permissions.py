"""What somebody allowed the apps on this Mac: four permissions under Privacy & Security, and system extensions. kitroll
reads macOS's own record of them, never changes it, and saves what was allowed to an app that is here. In a Mac's folder
they are in checklist.toml, and each has a step for a person.

What was refused is never saved. What looks different from what kitroll knows is an error or waits: if it was taken for
"nothing is allowed", a save would take everything out of the folder."""

import logging
import os
import re
import sqlite3
from collections.abc import Collection, Iterator, Mapping, Sequence
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from kitroll import files, toml_file
from kitroll.app_settings import installed
from kitroll.casks import App
from kitroll.errors import KitrollError
from kitroll.parts import Commands, Item, Result
from kitroll.runner import Runner
from kitroll.saved_settings import without_home

# The first word of an item's name. All permissions are one group too: they can be read together or not at all
PERMISSION, EXTENSION = "permission", "extension"
CHECKLIST = "checklist.toml"

# macOS's record of the permissions, which can be read only with Full Disk Access
RECORD = Path("/Library/Application Support/com.apple.TCC/TCC.db")
AN_APP, A_PATH = 0, 1  # client_type: whether client is an app's identifier or the path of a program
REFUSED, ALLOWED = 0, 2  # auth_value. It has more, such as one for a single session


@dataclass(frozen=True)
class Permission:
    service: str  # what the record calls it
    label: str  # what System Settings calls it


# By the name of their table in the file
PERMISSIONS = {
    "accessibility": Permission("kTCCServiceAccessibility", "Accessibility"),
    "full_disk_access": Permission("kTCCServiceSystemPolicyAllFiles", "Full Disk Access"),
    "input_monitoring": Permission("kTCCServiceListenEvent", "Input Monitoring"),
    "screen_recording": Permission("kTCCServiceScreenCapture", "Screen & System Audio Recording"),
}
TABLES = (*PERMISSIONS, EXTENSION)

COLUMNS = "enabled\tactive\tteamID\tbundleID (version)\tname\t[state]"
# The first column is a * for one that is on, and the last one says more
ROW = re.compile(r"(?P<on>\*?)\t\*?\t[^\t]*\t(?P<identifier>[^\t ]+) \([^\t]*\)\t(?P<name>[^\t]*)\t\[(?P<state>.+)\]")
# The states of an extension that nobody approved, that was turned off or that is on its way out. macOS has others that
# are only on the way to on, such as while an app updates
OFF = {
    "activated waiting for user",
    "activated disabled",
    "terminated waiting to uninstall on reboot",
    "uninstalling",
    "uninstalled",
}
INSIDE = "Contents/Library/SystemExtensions"  # where an app has its extensions, each by its identifier

_log = logging.getLogger(__name__)


class Permissions:
    noun = "permission"

    def __init__(self, runner: Runner) -> None:
        self._runner = runner
        self._unsure: dict[str, str] = {}  # what the last read couldn't tell, by the name of an item or a group
        self._programs: dict[str, str] = {}  # and what it saw that isn't for an app

    def commands(self) -> Mapping[str, Commands]:
        return {}

    def read(self) -> list[Item]:
        self._unsure, self._programs = {}, {}
        here = installed()
        items = {}
        for item, allowed in (*self._permissions(here), *self._extensions(here.values())):
            if allowed:
                items[item.name] = item  # an extension can be listed twice, with its old version
            elif allowed is None:
                self._unsure[item.name] = "macOS doesn't say whether it is allowed now"
        return list(items.values())

    def _permissions(self, here: Mapping[str, App]) -> Iterator[tuple[Item, bool | None]]:
        """Those of the apps that are here, each with whether it is allowed. None if that can't be told."""
        if not os.access(RECORD, os.R_OK):  # not by opening it: macOS could ask on the screen
            self._unsure[PERMISSION] = "kitroll needs Full Disk Access to read which ones were allowed"
            return
        for table, client, kind, value in _recorded():
            allowed = {REFUSED: False, ALLOWED: True}.get(value)
            if kind == AN_APP and client in here:
                yield _item(table, client, here[client].name), allowed
            elif kind == A_PATH and allowed and os.path.exists(client):
                self._programs[f"{PERMISSION} {table} {without_home(client)}"] = (
                    "it is for a program and not an app, so it isn't saved: the path can differ on another Mac. To "
                    "keep it, add a step of your own to steps in kitroll.toml"
                )
            elif allowed:
                _log.debug(f"{PERMISSION} {table} {client} isn't saved: no app here has it, or it is Apple's")

    def _extensions(self, here: Collection[App]) -> Iterator[tuple[Item, bool | None]]:
        """The same for system extensions."""
        printed = self._runner.run(["systemextensionsctl", "list"]).stdout.decode("utf-8", "replace")
        for identifier, name, allowed in _listed(printed):
            if any(os.path.exists(app.path / INSIDE / f"{identifier}.systemextension") for app in here):
                yield _item(EXTENSION, identifier, name), allowed
            elif allowed:
                _log.debug(f"{EXTENSION} {identifier} isn't saved: no app here has it")

    def to_close(self, items: Sequence[Item]) -> Sequence[str]:
        return ()

    def apply(self, items: Sequence[Item]) -> Iterator[Result]:
        """Nothing: every item has a step, so the core gives this none."""
        return iter(())

    def load(self, folder: Path) -> list[Item]:
        checklist = folder / CHECKLIST
        saved = toml_file.read(checklist) or {}
        items = []
        for table in TABLES:
            names = saved.get(table, {})
            if not isinstance(names, dict) or not all(isinstance(name, str) for name in names.values()):
                raise KitrollError(f"{checklist}: {table} must be a table with a name for each identifier")
            items += [_item(table, identifier, name) for identifier, name in names.items()]
        return items

    def store(self, folder: Path, items: Sequence[Item]) -> None:
        tables: dict[str, dict[str, object]] = {}
        for item in items:
            table, identifier = item.name.removeprefix(f"{PERMISSION} ").split(" ", 1)
            tables.setdefault(table, {})[identifier] = item.shown
        checklist = folder / CHECKLIST
        text = checklist.read_text(encoding="utf-8") if checklist.exists() else ""
        files.replace_or_remove(checklist, toml_file.with_tables(text, TABLES.__contains__, tables))

    def gaps(self) -> dict[str, str]:
        return {name: why for name, why in self._unsure.items() if name == PERMISSION} | self._programs

    def protected(self, items: Sequence[Item]) -> Sequence[str]:
        return [PERMISSION] if PERMISSION in self._unsure else []

    def why_unsure(self, item: Item) -> str | None:
        return self._unsure.get(item.name) or self._unsure.get(item.group)

    def needs_first(self, item: Item) -> None:
        return None


def _item(table: str, identifier: str, name: str) -> Item:
    """Only the identifier counts, as for a download: the name can change with a version."""
    if table == EXTENSION:
        step = f"approve {name} in System Settings > General > Login Items & Extensions"
        return Item(f"{EXTENSION} {identifier}", shown=name, step=step)
    label = PERMISSIONS[table].label
    step = f"allow {label} for {name} in System Settings > Privacy & Security > {label}"
    return Item(f"{PERMISSION} {table} {identifier}", shown=name, group=PERMISSION, step=step)


def _recorded() -> list[tuple[str, str, int, int]]:
    """Each of the PERMISSIONS that macOS has a record of, by its name here, with client, client_type and auth_value."""
    names = {permission.service: name for name, permission in PERMISSIONS.items()}
    try:
        with closing(sqlite3.connect(f"{RECORD.as_uri()}?mode=ro", uri=True)) as record:
            rows = record.execute("SELECT service, client, client_type, auth_value FROM access").fetchall()
    except sqlite3.Error as e:  # its text can quote a row
        raise KitrollError("kitroll can't read macOS's record of permissions", unlogged=f": {e}") from e
    found = [(names[service], *rest) for service, *rest in rows if service in names]
    # What can read it has Full Disk Access, so there is at least that one
    if not found or any(kind not in (AN_APP, A_PATH) for _, _, kind, _ in found):
        raise KitrollError("kitroll doesn't understand macOS's record of permissions")
    return found


def _listed(printed: str) -> Iterator[tuple[str, str, bool | None]]:
    """The identifier and the name of each extension, and whether it is on. None if that can't be told. The first line
    has how many there are, and each category has a heading, the names of the columns, and a line for each extension."""
    first, *lines = printed.split("\n")
    found = [row for line in lines if (row := ROW.fullmatch(line))]
    if first != f"{len(found)} extension(s)" or (found and COLUMNS not in lines):
        raise KitrollError(
            "kitroll doesn't understand what systemextensionsctl printed", unlogged=f":\n{printed.strip()}"
        )
    for row in found:
        on = False if row["state"] in OFF else True if row["on"] else None
        yield row["identifier"], row["name"] or row["identifier"], on
