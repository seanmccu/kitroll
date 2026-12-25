"""The settings of the installed apps that aren't Apple's, from where macOS keeps those of every app, by its identifier.
kitroll knows no app by name: what isn't a setting that somebody chose is left out by rules that are the same for all
(app_rules.py). In a Mac's folder they are next to those of macOS (saved_settings.py).

An app that runs would write its own settings over those that an apply sets, so it is quit for that moment."""

import logging
import re
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path
from typing import Any

from kitroll import apps, preferences, running
from kitroll.app_rules import SHORTCUTS, left_out
from kitroll.casks import apps_in
from kitroll.errors import KitrollError
from kitroll.machine_file import MachineFile
from kitroll.parts import Commands, Item, Result, on_screen
from kitroll.runner import Runner
from kitroll.saved_settings import is_apples, load_apps, store_apps, with_home, without_home

KIND = "setting"
# An app can say that it has any identifier, and this one becomes the name of a file, and a domain for the program
# defaults. That takes one with a / for a path, and -g and .GlobalPreferences for the settings that all apps share
IDENTIFIER = re.compile(r"[A-Za-z0-9][\w.-]*", re.ASCII)
LINE = 60  # how long a value can be to be shown

_log = logging.getLogger(__name__)


class AppSettings:
    noun = "app setting"

    def __init__(self, runner: Runner, choices: MachineFile) -> None:
        self._runner, self._choices = runner, choices
        self._unsure: dict[str, str] = {}  # the apps that the last read couldn't read, by the group of their items
        self._refused: dict[str, str] = {}  # and those that it didn't try to
        self._named: set[str] = set()  # the apps that the user was told of, which an apply may quit

    def commands(self) -> Mapping[str, Commands]:
        return {}

    def read(self) -> list[Item]:
        self._unsure, self._refused = {}, {}
        items = []
        for identifier in _installed():
            if not IDENTIFIER.fullmatch(identifier):
                self._refused[_group(identifier)] = (
                    "its settings can't be saved, since the app's identifier has a character that none should have"
                )
            # One with a pair of commands exports its settings itself
            elif not ((app := self._choices.apps.get(identifier)) and app.save):
                items += _items(identifier, self._chosen(identifier))
        return items

    def _chosen(self, identifier: str) -> dict[str, object]:
        """The settings of an app that count as chosen."""
        try:
            here = preferences.read(self._runner, identifier)
        except KitrollError as e:  # such as Protected
            self._unsure[_group(identifier)] = str(e)
            return {}
        chosen = {}
        for name, value in without_home(here).items():
            if left := left_out(name, value):
                _log.debug(f"{identifier}: {left.name} isn't saved: {left.reason}")
            else:
                chosen[name] = value
        return chosen

    def interrupts(self, items: Sequence[Item]) -> list[str]:
        self._named = set()
        wanted = {_split(item)[0] for item in items if item.group not in self._unsure}
        if not wanted:
            return []
        try:
            # If it runs more than once, the one that kitroll runs in counts
            found = sorted(running.running(self._runner), key=lambda app: app.has_kitroll)
            here = {app.identifier: app for app in found if app.identifier in wanted}
        except KitrollError as e:  # then none is quit
            return [f"kitroll can't tell which apps are running, so the settings of those that are will wait: {e}"]
        self._named = set(here)
        return [
            f"{app.name}: kitroll runs in it, so its settings wait. To set them, run kitroll in another terminal, or "
            "over SSH"
            if app.has_kitroll
            else f"{app.name}: quits while its settings are set, and is started again"
            for app in sorted(here.values(), key=lambda app: app.name)
        ]

    def apply(self, items: Sequence[Item]) -> Iterator[Result]:
        """All settings of an app in one go, so that it is closed only once, and as short as possible."""
        by_app: dict[str, list[Item]] = {}
        for item in items:
            by_app.setdefault(_split(item)[0], []).append(item)
        installed = _installed()
        for identifier, wanted in by_app.items():
            problem = None
            try:
                if identifier not in installed:
                    raise KitrollError("the app isn't on this Mac")
                self._set(identifier, dict(_setting(item) for item in wanted))
            except KitrollError as e:
                # Also NotStarted. The settings are there then, so they no longer wait for the next apply. But the Mac
                # isn't as it was, and only this says what to do
                problem = e
            yield from (Result(item.name, problem) for item in wanted)

    def _set(self, identifier: str, settings: Mapping[str, object]) -> None:
        here = preferences.read(self._runner, identifier)
        if all(here.get(name) == value for name, value in settings.items()):
            return
        # All of them, since the app can write its own as it quits
        with running.closed(self._runner, identifier, may_quit=identifier in self._named):
            preferences.write(self._runner, identifier, settings)

    def load(self, folder: Path) -> list[Item]:
        saved = load_apps(self._runner, folder)
        return [item for identifier, settings in saved.items() for item in _items(identifier, settings)]

    def store(self, folder: Path, items: Sequence[Item]) -> None:
        by_app: dict[str, dict[str, object]] = {}
        for item in items:
            identifier, name = _split(item)
            by_app.setdefault(identifier, {})[name] = item.value
        store_apps(self._runner, folder, by_app)

    def gaps(self) -> Mapping[str, str]:
        return self._unsure | self._refused

    def why_unsure(self, item: Item) -> str | None:
        return self._unsure.get(item.group)

    def needs_first(self, item: Item) -> None:
        return None


def _installed() -> list[str]:
    """The identifier of every app that isn't Apple's, each once."""
    found = (app.identifier for app in apps_in(apps.APPLICATIONS))
    return list(dict.fromkeys(identifier for identifier in found if identifier and not is_apples(identifier)))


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
