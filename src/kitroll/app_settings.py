"""The settings of the installed apps that aren't Apple's, from where macOS keeps those of every app, by its identifier.
kitroll knows no app by name: what isn't a setting that somebody chose is left out by rules that are the same for all
(app_rules.py). In a Mac's folder they are next to those of macOS (saved_settings.py).

An app that runs would write its own settings over those that an apply sets, so those of one that runs wait."""

import logging
import os
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path
from typing import Any

from kitroll import apps, preferences
from kitroll.app_rules import SHORTCUTS, left_out
from kitroll.casks import apps_in
from kitroll.errors import KitrollError
from kitroll.machine_file import MachineFile
from kitroll.parts import Commands, Item, Result, on_screen
from kitroll.runner import Runner
from kitroll.running import running
from kitroll.saved_settings import IDENTIFIER, is_apples, load_apps, store_apps, with_home, without_home

KIND = "setting"
LINE = 60  # how long a value can be to be shown
# What macOS sets for an app and all that the app starts, such as a shell. It isn't documented
STARTED_BY = "__CFBundleIdentifier"

_log = logging.getLogger(__name__)


class AppSettings:
    noun = "app setting"

    def __init__(self, runner: Runner, choices: MachineFile) -> None:
        self._runner, self._choices = runner, choices
        self._unsure: dict[str, str] = {}  # the apps that the last read couldn't read, by the group of their items
        self._refused: dict[str, str] = {}  # and those that it didn't try to

    def commands(self) -> Mapping[str, Commands]:
        return {}

    def read(self) -> list[Item]:
        self._unsure, self._refused = {}, {}
        items = []
        for identifier in installed():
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

    def to_close(self, items: Sequence[Item]) -> list[str]:
        wanted = {_split(item)[0] for item in items if item.group not in self._unsure}
        try:
            here = running(self._runner)
        except KitrollError:  # the apply says so, for each app
            return []
        return sorted(_in_use(identifier, name) for identifier, name in here.items() if identifier in wanted)

    def apply(self, items: Sequence[Item]) -> Iterator[Result]:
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
                    raise KitrollError(_in_use(identifier, name, ": close it, and apply again"))
                preferences.write(self._runner, identifier, dict(_setting(item) for item in wanted))
            except KitrollError as e:
                problem = e
            yield from (Result(item.name, problem) for item in wanted)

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


def installed() -> list[str]:
    """The identifier of every app that isn't Apple's, each once."""
    found = (app.identifier for app in apps_in(apps.APPLICATIONS))
    return list(dict.fromkeys(identifier for identifier in found if identifier and not is_apples(identifier)))


def _in_use(identifier: str, name: str, to_do: str = "") -> str:
    """What to say of an app that is running, with what to do about it. Closing the one that kitroll runs in, such as a
    terminal, would stop kitroll."""
    if identifier == os.environ.get(STARTED_BY):
        to_do = ", and kitroll runs in it: close it, and run kitroll in another terminal or over SSH"
    return f"{name} is running{to_do}"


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
