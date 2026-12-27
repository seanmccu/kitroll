"""The settings of the installed apps that aren't Apple's, from where macOS keeps those of every app, by its identifier.
kitroll knows no app by name: what isn't a setting that somebody chose is left out by rules that are the same for all
(app_rules.py). In a Mac's folder they are next to those of macOS (saved_settings.py).

An app that runs would write its own settings over those that a restore sets, so those of one that runs wait."""

import logging
import os
from collections.abc import Callable, Iterator, Mapping, Sequence
from fnmatch import fnmatchcase
from glob import glob
from pathlib import Path, PurePosixPath
from typing import Any

from kitroll import apps, preferences
from kitroll.app_rules import SHORTCUTS, left_out
from kitroll.casks import App, Cask, apps_in, find_cask
from kitroll.errors import KitrollError
from kitroll.full_disk_access import STARTED_BY
from kitroll.machine_file import MachineFile
from kitroll.parts import Commands, Item, Result, Step, on_screen
from kitroll.runner import Runner
from kitroll.running import running
from kitroll.saved_settings import IDENTIFIER, is_apples, load_apps, store_apps, with_home, without_home

KIND = "setting"
LINE = 60  # how long a value can be to be shown
PLACES = 3  # how many places to look in are named for an app, at most. Few apps have more

_log = logging.getLogger(__name__)


class AppSettings:
    noun = "app setting"

    def __init__(self, home: Path, runner: Runner, choices: MachineFile, casks: Callable[[], Sequence[Cask]]) -> None:
        """casks gives all of Homebrew's own. They are only for the gaps, so without them the rest works."""
        self._home, self._runner, self._choices, self._casks = home, runner, choices, casks
        self._unsure: dict[str, str] = {}  # the apps that the last read couldn't read, by the group of their items
        self._protected: set[str] = set()  # and those of them that macOS protects
        self._refused: dict[str, str] = {}  # and those that it didn't try to
        self._empty: dict[str, App] = {}  # and those where nothing counted as chosen, by their identifier
        self._saved: Mapping[str, object] = {}  # what the Mac's folder that was loaded last has, by identifier

    def commands(self) -> Mapping[str, Commands]:
        return {}

    def read(self) -> list[Item]:
        self._unsure, self._protected, self._refused, self._empty = {}, set(), {}, {}
        items = []
        for identifier, app in installed().items():
            if not IDENTIFIER.fullmatch(identifier):
                self._refused[_group(identifier)] = (
                    "its settings can't be saved, since the app's identifier has a character that none should have"
                )
            # One with a pair of commands exports its settings itself
            elif not ((choices := self._choices.apps.get(identifier)) and choices.save):
                chosen = self._chosen(identifier)
                items += _items(identifier, chosen)
                if not chosen and _group(identifier) not in self._unsure:
                    self._empty[identifier] = app
        return items

    def _chosen(self, identifier: str) -> dict[str, object]:
        """The settings of an app that count as chosen."""
        try:
            here = preferences.read(self._runner, identifier)
        except KitrollError as e:
            self._unsure[_group(identifier)] = str(e)
            if isinstance(e, preferences.Protected):
                self._protected.add(_group(identifier))
            return {}
        chosen = {}
        for name, value in without_home(here).items():
            if left := left_out(name, value):
                _log.debug(f"{identifier}: {left.name} isn't saved: {left.reason}")
            else:
                chosen[name] = value
        return chosen

    def to_close(self, items: Sequence[Item]) -> list[str]:
        return sorted(_in_use(identifier, name) for identifier, name in self._running(items).items())

    def _running(self, items: Sequence[Item]) -> dict[str, str]:
        """The apps that these settings are of and that run now, by identifier, each with its name."""
        wanted = {_split(item)[0] for item in items if item.group not in self._unsure}
        try:
            here = running(self._runner)
        except KitrollError:  # the restore says so, for each app
            return {}
        return {identifier: name for identifier, name in here.items() if identifier in wanted}

    def restore(self, items: Sequence[Item]) -> Iterator[Result]:
        by_app: dict[str, list[Item]] = {}
        for item in items:
            by_app.setdefault(_split(item)[0], []).append(item)
        here = installed()
        for identifier, wanted in by_app.items():
            problem = None
            try:
                if identifier not in here:
                    raise KitrollError("the app isn't on this Mac")
                if why := self._unsure.get(_group(identifier)):  # such as Protected. Closing the app wouldn't help
                    raise KitrollError(why)
                # Only now: it can have been closed since the question, or started by its installer
                if name := running(self._runner).get(identifier):
                    raise KitrollError(_in_use(identifier, name, ": close it, and restore again"))
                preferences.write(self._runner, identifier, dict(_setting(item) for item in wanted))
            except KitrollError as e:
                problem = e
            yield from (Result(item.name, problem) for item in wanted)

    def replaced(self, items: Sequence[Item]) -> list[Item]:
        here: dict[str, dict[str, Any]] = {}
        for identifier in {_split(item)[0] for item in items}:
            try:
                here[identifier] = preferences.read(self._runner, identifier)
            except KitrollError as e:  # a restore then leaves the app alone
                self._unsure[_group(identifier)] = str(e)
        replaced = []
        for item in items:
            name, new = _setting(item)
            old = here.get(_split(item)[0], {}).get(name)
            if old not in (None, new):
                replaced.append(Item(item.name, old, group=item.group))
        return replaced

    def to_do(self, waits: Sequence[tuple[Item, str]]) -> Mapping[str, Step]:
        """Only for an app that runs now, and not for one that did when a restore came to it."""
        items = [item for item, _ in waits]
        here = self._running(items)
        return {item.name: _close(app, here[app]) for item in items if (app := _split(item)[0]) in here}

    def load(self, folder: Path) -> list[Item]:
        saved = self._saved = load_apps(self._runner, folder)
        return [item for identifier, settings in saved.items() for item in _items(identifier, settings)]

    def store(self, folder: Path, items: Sequence[Item]) -> None:
        by_app: dict[str, dict[str, object]] = {}
        for item in items:
            identifier, name = _split(item)
            by_app.setdefault(identifier, {})[name] = item.value
        store_apps(self._runner, folder, by_app)

    def gaps(self) -> Mapping[str, str]:
        return self._unsure | self._refused | dict(self._not_found())

    def _not_found(self) -> Iterator[tuple[str, str]]:
        """The apps that nothing is saved of, with where to look for what somebody set in them."""
        # What the folder has of an app is listed already, as waiting or gone
        empty = {identifier: app for identifier, app in self._empty.items() if identifier not in self._saved}
        try:
            casks = self._casks() if empty else ()
        except (KitrollError, OSError) as e:  # only the places are missing then
            _log.debug(f"no places to look for settings in: {e}")
            casks = ()
        for identifier, app in empty.items():
            token = find_cask(app, casks)
            places = [place for cask in casks if cask.token == token for place in cask.places]
            container = f"~/Library/Containers/{identifier}"  # macOS makes one for each sandboxed app
            if any(_is_in(file, place) for file in self._choices.files for place in (*places, container)):
                continue
            look_in = " or ".join((self._here(places) or self._here([container]))[:PLACES])
            to_do = (
                f"Look for a config file in {look_in}"
                if look_in
                else "If the app can export them, add a pair of commands to kitroll.toml"
            )
            yield _group(identifier), f"no settings of {app.name} found. {to_do}"

    def _here(self, places: Sequence[str]) -> list[str]:
        """The places that are on this Mac. This opens none of them: macOS could ask on the screen whether it may."""
        found = (path for place in places for path in sorted(glob(place.removeprefix("~/"), root_dir=self._home)))
        return [f"~/{path}" for path in found]

    def protected(self, items: Sequence[Item]) -> list[str]:
        wanted = {item.group: _split(item)[0] for item in items}
        cant_change = {group for group, identifier in wanted.items() if not preferences.can_write(identifier)}
        return sorted(self._protected | cant_change)

    def why_unsure(self, item: Item) -> str | None:
        return self._unsure.get(item.group)

    def needs_first(self, item: Item) -> None:
        return None


def installed() -> dict[str, App]:
    """Every app that isn't Apple's, by its identifier."""
    here = apps_in(apps.APPLICATIONS)
    return {app.identifier: app for app in here if app.identifier and not is_apples(app.identifier)}


def _is_in(file: str, place: str) -> bool:
    """Whether a file, as a path in the home folder, is a place or in one. A place can have a * in it."""
    path = PurePosixPath("~", file)
    return any(fnmatchcase(str(part), place) for part in (path, *path.parents))


def _in_use(identifier: str, name: str, to_do: str = "") -> str:
    """What to say of an app that is running, with what to do about it. Closing the one that kitroll runs in, such as a
    terminal, would stop kitroll."""
    if identifier == os.environ.get(STARTED_BY):
        to_do = ", and kitroll runs in it: close it, and run kitroll in another terminal or over SSH"
    return f"{name} is running{to_do}"


def _close(identifier: str, name: str) -> Step:
    """The step for an app that is running. It can have no window, so it says how."""
    if identifier == os.environ.get(STARTED_BY):
        about = "and run kitroll in another terminal or over SSH, since kitroll runs in it"
    else:
        about = "with Quit in its menu, so that a restore can set its settings"
    return Step(f"close {name}", about, then_restore=True)


def _group(identifier: str) -> str:
    return f"{KIND} {identifier}"


def _items(identifier: str, settings: Mapping[str, Any]) -> list[Item]:
    group = _group(identifier)
    return [Item(f"{group} {name}", value, _shown(value), group, whole=True) for name, value in settings.items()]


def _shown(value: object) -> str:
    """A value on the screen. Nothing for one that doesn't fit on a line, or would change the terminal."""
    text = "" if isinstance(value, dict | list) else on_screen(value)
    return text if len(text) <= LINE and text.isprintable() else ""


def _split(item: Item) -> tuple[str, str]:
    """The identifier of the app, and the name of the setting, which can have spaces."""
    return item.group.removeprefix(f"{KIND} "), item.name.removeprefix(f"{item.group} ")


def _setting(item: Item) -> tuple[str, object]:
    """The name and the value to set on this Mac. In a shortcut, ~ is the Option key and never the home folder."""
    name = _split(item)[1]
    return name, item.value if name == SHORTCUTS else with_home(item.value)
