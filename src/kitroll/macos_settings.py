"""macOS's own settings, such as those of the Dock, Finder and the keyboard: the ones on kitroll's list
(macos-settings.toml) that somebody chose on this Mac, as far as macOS shows it. In a Mac's folder they are in
settings.toml.

In the names of items and in settings.toml, a domain is called as macOS calls it, with currentHost in front for the
settings that macOS keeps for one Mac only."""

import tomllib
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Any

from kitroll import files, preferences, toml_file
from kitroll.errors import KitrollError
from kitroll.parts import Item, Result, on_screen
from kitroll.runner import Runner

FILE = "settings.toml"
KIND = "setting"
ONE_MAC = "currentHost "
TYPES: dict[str, type] = {"bool": bool, "int": int, "float": float, "string": str}
# Two settings for one choice in System Settings: light, dark or auto
DARK, AUTO = "AppleInterfaceStyle", "AppleInterfaceStyleSwitchesAutomatically"
# How macOS reads text for true or false, which defaults write leaves if it isn't given a type
WORDS = {"yes": 1, "true": 1, "no": 0, "false": 0}
NOT_KNOWN = "update kitroll, since this version doesn't know the setting"


@dataclass(frozen=True)
class Setting:
    """What the list says about a setting. The comment at its top explains each of these."""

    type: type
    about: str
    defaults: tuple[object, ...]
    restart: str = ""
    sign_out: bool = False


def known() -> dict[str, dict[str, Setting]]:
    """The list: the settings of each domain, by their names."""
    text = resources.files("kitroll").joinpath("macos-settings.toml").read_text(encoding="utf-8")
    return {
        domain: {name: _setting(**said) for name, said in settings.items()}
        for domain, settings in tomllib.loads(text).items()
    }


def _setting(*, type: str, default: object, **said: Any) -> Setting:
    return Setting(TYPES[type], defaults=tuple(default) if isinstance(default, list) else (default,), **said)


class MacosSettings:
    noun = "setting"

    def __init__(self, runner: Runner) -> None:
        self._runner = runner
        self._known = known()
        self._unsure: dict[str, str] = {}  # what the last read couldn't tell, by the name of an item or a group

    def read(self) -> list[Item]:
        self._unsure = {}
        return [_item(domain, name, value) for domain in self._known for name, value in self._changed(domain).items()]

    def _changed(self, domain: str) -> dict[str, object]:
        """The settings of a domain that somebody chose."""
        try:
            here = preferences.read(self._runner, _bare(domain), this_mac_only=domain.startswith(ONE_MAC))
        except preferences.Protected as e:
            self._unsure[f"{KIND} {domain}"] = str(e)
            return {}
        changed = {}
        for name, setting in self._known[domain].items():
            if name not in here:
                continue
            value = _typed(here[name], setting.type)
            if value is None:
                self._unsure[f"{KIND} {domain} {name}"] = (
                    "this Mac has a value that kitroll doesn't understand. Set it again, or add it to skip"
                )
            elif value not in setting.defaults:
                changed[name] = _without_home(value)
        if changed.get(AUTO):
            changed.pop(DARK, None)  # macOS turns it on and off itself then, twice a day
        elif DARK in changed:
            changed[AUTO] = False  # said too, or a Mac on auto would stay on it
        return changed

    def apply(self, items: Sequence[Item]) -> Iterator[Result]:
        domains: dict[str, list[Item]] = {}
        for item in items:
            domains.setdefault(_split(item)[0], []).append(item)
        restart = set()
        for domain, wanted in domains.items():
            values = {_split(item)[1]: _with_home(item.value) for item in wanted}
            try:
                preferences.write(self._runner, _bare(domain), values, this_mac_only=domain.startswith(ONE_MAC))
            except KitrollError as e:
                yield from (Result(item.name, e) for item in wanted)
                continue
            for item in wanted:
                setting = self._known[domain][_split(item)[1]]
                restart.add(setting.restart)
                yield Result(item.name, sign_out=setting.sign_out)
        # Once each, at the end. killall fails if there is no such process, which is fine: it gets them when it starts
        for process in sorted(restart - {""}):
            self._runner.run(["killall", process], check=False)

    def load(self, folder: Path) -> list[Item]:
        path = folder / FILE
        items = []
        for domain, values in (toml_file.read(path) or {}).items():
            if not isinstance(values, dict):
                raise KitrollError(f"{path}: {toml_file.quote_key(domain)} must be a table")
            for name, value in values.items():
                setting = self._known.get(domain, {}).get(name)
                typed = _typed(value, setting.type) if setting else value
                if typed is None:
                    raise KitrollError(
                        f"{path}: {toml_file.quote_key(name)} in [{toml_file.quote_key(domain)}] has a value of "
                        "another type than the setting"
                    )
                # A folder can come from a Mac with a newer kitroll, or from before a setting was taken off the list
                items.append(_item(domain, name, typed, step="" if setting else NOT_KNOWN))
        return items

    def store(self, folder: Path, items: Sequence[Item]) -> None:
        tables: dict[str, dict[str, object]] = {}
        for item in items:
            domain, name = _split(item)
            tables.setdefault(domain, {})[name] = item.value
        notes = {domain: {name: s.about for name, s in settings.items()} for domain, settings in self._known.items()}
        files.replace_or_remove(folder / FILE, toml_file.dump(tables, notes))

    def gaps(self) -> Mapping[str, str]:
        return self._unsure

    def why_unsure(self, item: Item) -> str | None:
        return self._unsure.get(item.name) or self._unsure.get(item.group)


def _item(domain: str, name: str, value: object, step: str = "") -> Item:
    group = f"{KIND} {domain}"
    return Item(f"{group} {name}", value, on_screen(value), group, step)


def _split(item: Item) -> tuple[str, str]:
    """The domain and the name of a setting. Both can have spaces."""
    return item.group.removeprefix(f"{KIND} "), item.name.removeprefix(f"{item.group} ")


def _bare(domain: str) -> str:
    """A domain as the program defaults calls it."""
    return domain.removeprefix(ONE_MAC)


def _typed(value: object, wanted: type) -> object | None:
    """A value as the type of its setting, or None if it can't be. macOS takes 1, 1.0, true and the text YES for the
    same, and any of them can be there, depending on what wrote it."""
    if wanted is str:
        return value if isinstance(value, str) else None
    if isinstance(value, str):
        value = WORDS.get(value.lower(), value)
    if not isinstance(value, str | int | float):
        return None
    try:
        number = float(value)
    except ValueError:
        return None
    return None if wanted is int and not number.is_integer() else wanted(number)


def _without_home(value: object) -> object:
    """A path in the home folder with ~ in its place, since the account can have another name on another Mac."""
    return _swapped(value, _homes())


def _with_home(value: object) -> object:
    return _swapped(value, [(short, home) for home, short in _homes()])


def _homes() -> list[tuple[str, str]]:
    """The home folder as a path and as a URL, which Finder uses, each with what is saved for it."""
    return [(str(preferences.HOME), "~"), (preferences.HOME.as_uri(), "file://~")]


def _swapped(value: object, starts: Sequence[tuple[str, str]]) -> object:
    for old, new in starts:
        if isinstance(value, str) and (value == old or value.startswith(f"{old}/")):
            return new + value.removeprefix(old)
    return value
