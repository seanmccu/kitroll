"""What somebody allowed the apps on this Mac: four permissions under Privacy & Security, and system extensions. kitroll
reads macOS's own record of them, never changes it, and saves what was allowed to an app that is here and isn't Apple's.
In a Mac's folder they are in checklist.toml, and each has a step for a person.

What was refused is never saved, and neither is what an app that is gone was allowed: the record can still have that.
What looks different from what kitroll knows is an error or waits. If it was taken for "nothing is allowed", a save
would take everything out of the folder."""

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
from kitroll.parts import Commands, Item, Place, Result, Step, pane
from kitroll.runner import Runner
from kitroll.saved_settings import is_apples, without_home

# The first word of an item's name, and the name of all of them together: permissions are read together or not at all
PERMISSION, EXTENSION = "permission", "extension"
CHECKLIST = "checklist.toml"

# macOS's record of the permissions, which can be read only with Full Disk Access
RECORD = Path("/Library/Application Support/com.apple.TCC/TCC.db")
AN_APP, A_PATH = 0, 1  # client_type: whether client is an app's identifier or the path of a program
REFUSED, ALLOWED = 0, 2  # auth_value. It has more, such as one for a single session


@dataclass(frozen=True)
class Pane:
    """A list in System Settings, where a person allows one app after the other."""

    kind: str
    known_as: str  # what macOS calls it, in its record or in its list of extensions
    todo: str
    place: Place


def _privacy(service: str, label: str, anchor: str) -> Pane:
    todo = f"allow {label} in System Settings > Privacy & Security"
    return Pane(PERMISSION, service, todo, pane(f"com.apple.settings.PrivacySecurity.extension?{anchor}"))


def _extensions(category: str, label: str) -> Pane:
    known_as = f"com.apple.system_extension.{category}"
    todo = f"allow the extension in System Settings > General > Login Items & Extensions > {label}"
    return Pane(EXTENSION, known_as, todo, pane(f"com.apple.ExtensionsPreferences?extensionPointIdentifier={known_as}"))


# By the name of their table in the file. Which one an extension is in is saved, since a Mac that doesn't have the
# extension yet can't tell. Each was opened on macOS 27.2.1, but of those for extensions only the one for the network
PANES = {
    "accessibility": _privacy(
        "kTCCServiceAccessibility",
        "Accessibility (or Device Control and Data Access)",
        "Privacy_Accessibility",
    ),
    "camera_extension": _extensions("cmio", "Camera Extensions"),
    "driver_extension": _extensions("driver_extension", "Driver Extensions"),
    "endpoint_security": _extensions("endpoint_security", "Endpoint Security Extensions"),
    "full_disk_access": _privacy("kTCCServiceSystemPolicyAllFiles", "Full Disk Access", "Privacy_AllFiles"),
    "input_monitoring": _privacy("kTCCServiceListenEvent", "Input Monitoring", "Privacy_ListenEvent"),
    "network_extension": _extensions("network_extension", "Network Extensions"),
    "screen_recording": _privacy(
        "kTCCServiceScreenCapture", "Screen & System Audio Recording", "Privacy_ScreenCapture"
    ),
}
TABLES = {its.known_as: table for table, its in PANES.items()}

COLUMNS = "enabled\tactive\tteamID\tbundleID (version)\tname\t[state]"
# The first column is a * for one that is on, and the last one says more
ROW = re.compile(r"(?P<on>\*?)\t\*?\t[^\t]*\t(?P<identifier>[^\t ]+) \([^\t]*\)\t[^\t]*\t\[(?P<state>.+)\]")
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

    def commands(self) -> Mapping[str, Commands]:
        return {}

    def read(self) -> list[Item]:
        self._unsure = {}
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
            elif allowed:
                if kind == A_PATH:
                    why = "it is for a program and not an app"
                else:
                    why = "the app is Apple's" if is_apples(client) else "the app isn't here"
                _log.debug(f"{PERMISSION} {table} {without_home(client)} isn't saved: {why}")

    def _extensions(self, here: Collection[App]) -> Iterator[tuple[Item, bool | None]]:
        """The same for system extensions."""
        printed = self._runner.run(["systemextensionsctl", "list"]).stdout.decode("utf-8", "replace")
        for table, identifier, allowed in _listed(printed):
            inside = f"{INSIDE}/{identifier}.systemextension"
            if app := next((app for app in here if os.path.exists(app.path / inside)), None):
                yield _item(table, identifier, app.name), allowed
            elif allowed:
                _log.debug(f"{EXTENSION} {table} {identifier} isn't saved: no app here has it")

    def to_close(self, items: Sequence[Item]) -> Sequence[str]:
        return ()

    def restore(self, items: Sequence[Item]) -> Iterator[Result]:
        """Nothing: every item has a step, so the core gives this none."""
        return iter(())

    def replaced(self, items: Sequence[Item]) -> Sequence[Item]:
        return ()

    def to_do(self, waits: Sequence[tuple[Item, str]]) -> Mapping[str, Step]:
        return {}

    def load(self, folder: Path) -> list[Item]:
        checklist = folder / CHECKLIST
        saved = toml_file.read(checklist) or {}
        items = []
        for table in PANES:
            names = saved.get(table, {})
            if not isinstance(names, dict) or not all(isinstance(name, str) for name in names.values()):
                raise KitrollError(f"{checklist}: {table} must be a table with a name for each identifier")
            items += [_item(table, identifier, name) for identifier, name in names.items()]
        return items

    def store(self, folder: Path, items: Sequence[Item]) -> None:
        tables: dict[str, dict[str, object]] = {}
        for item in items:
            _, table, identifier = item.name.split(" ", 2)
            tables.setdefault(table, {})[identifier] = item.shown
        checklist = folder / CHECKLIST
        text = checklist.read_text(encoding="utf-8") if checklist.exists() else ""
        files.replace_or_remove(checklist, toml_file.with_tables(text, PANES.__contains__, tables))

    def gaps(self) -> dict[str, str]:
        return {name: why for name, why in self._unsure.items() if name == PERMISSION}

    def protected(self, items: Sequence[Item]) -> Sequence[str]:
        return [PERMISSION] if PERMISSION in self._unsure else []

    def why_unsure(self, item: Item) -> str | None:
        return self._unsure.get(item.name) or self._unsure.get(item.group)

    def needs_first(self, item: Item) -> None:
        return None


def _item(table: str, identifier: str, name: str) -> Item:
    """name is the app's. Only the identifier counts, as for a download: the name can change with a version."""
    its = PANES[table]
    about = f"for {name}"
    if its.kind == EXTENSION:
        about += ". Open the app first: its extension is in the list only after the app has asked for it"
    return Item(f"{its.kind} {table} {identifier}", shown=name, group=its.kind, step=Step(its.todo, about, its.place))


def _recorded() -> list[tuple[str, str, int, int]]:
    """Each permission in macOS's record that has a table here: the table, client, client_type and auth_value."""
    try:
        with closing(sqlite3.connect(f"{RECORD.as_uri()}?mode=ro", uri=True)) as record:
            rows = record.execute("SELECT service, client, client_type, auth_value FROM access").fetchall()
    except sqlite3.Error as e:  # its text can quote a row
        raise KitrollError("kitroll can't read macOS's record of permissions", unlogged=f": {e}") from e
    found = [(TABLES[service], *rest) for service, *rest in rows if service in TABLES]
    # What can read it has Full Disk Access, so there is at least that one
    if not found or any(kind not in (AN_APP, A_PATH) for _, _, kind, _ in found):
        raise KitrollError("kitroll doesn't understand macOS's record of permissions")
    return found


def _listed(printed: str) -> Iterator[tuple[str, str, bool | None]]:
    """The table and the identifier of each extension, and whether it is on. None if that can't be told. The first line
    has how many there are, and each category has a heading, the names of the columns, and a line for each extension."""
    first, *lines = printed.split("\n")
    table, found = "", []
    for line in lines:
        if line.startswith("--- "):
            table = TABLES.get(line.split(" ")[1], "")
        elif row := ROW.fullmatch(line):
            found.append((table, row))
    known = all(table for table, _ in found) and (COLUMNS in lines or not found)
    if first != f"{len(found)} extension(s)" or not known:
        raise KitrollError(
            "kitroll doesn't understand what systemextensionsctl printed", unlogged=f":\n{printed.strip()}"
        )
    for table, row in found:
        on = False if row["state"] in OFF else True if row["on"] else None
        yield table, row["identifier"], on
