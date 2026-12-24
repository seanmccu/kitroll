"""macOS's own settings, such as those of the Dock, Finder and the keyboard: the ones on kitroll's list
(macos-settings.toml) that somebody chose on this Mac, as far as macOS shows it. In a Mac's folder they are in
settings.toml.

A setting that holds several things by name, such as Terminal's profiles, has an item for each of them. They are in a
property list under data/, one for each such setting.

In the names of items and in the folder, a domain is called as macOS calls it, with currentHost in front for the
settings that macOS keeps for one Mac only."""

import fnmatch
import re
import tomllib
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path
from typing import Any

from kitroll import files, nested, preferences, toml_file
from kitroll.errors import KitrollError
from kitroll.parts import NOT_KNOWN, Item, Result, on_screen
from kitroll.runner import Runner

FILE, DATA = "settings.toml", "data"
KIND = "setting"
ONE_MAC = "currentHost "
PLAIN: dict[str, type] = {"bool": bool, "int": int, "float": float, "string": str, "path": str, "list": list}
TYPES = PLAIN | {
    "apps": list,
    "folders": list,
    "shortcuts": dict,
    "menu items": dict,
    "profiles": dict,
    "input sources": dict,
    "modifier keys": dict,
}
# Two settings for one choice in System Settings: light, dark or auto
DARK, AUTO = "AppleInterfaceStyle", "AppleInterfaceStyleSwitchesAutomatically"
# How the desktop is grouped, and the order in each group
GROUPS, ORDER = "DesktopViewSettings/GroupBy", "DesktopViewSettings/IconViewSettings/arrangeBy"
# The settings with what is in the Dock, by their types, and what to do about something that isn't on this Mac
DOCK = {"apps": "Install", "folders": "Make"}
# How macOS reads text for true or false, which defaults write leaves if it isn't given a type
WORDS = {"yes": 1, "true": 1, "no": 0, "false": 0}


@dataclass(frozen=True)
class Setting:
    """What the list says about a setting. The comment at its top explains each of these."""

    kind: str
    about: str
    defaults: tuple[object, ...]
    restart: str = ""
    sign_out: bool = False

    @property
    def type(self) -> type:
        return TYPES[self.kind]


@dataclass(frozen=True)
class Entry:
    """One thing of a setting that holds several by name, such as one of Terminal's profiles."""

    setting: str
    key: str
    value: object = field(compare=False, repr=False)
    counts: object = field(repr=False)  # what of the value makes it another one


def known() -> dict[str, dict[str, Setting]]:
    """The list: the settings of each domain, by their names."""
    text = resources.files("kitroll").joinpath("macos-settings.toml").read_text(encoding="utf-8")
    return {
        domain: {name: _setting(**said) for name, said in settings.items()}
        for domain, settings in tomllib.loads(text).items()
    }


def _setting(*, type: str, default: object, **said: Any) -> Setting:
    return Setting(type, defaults=tuple(default) if isinstance(default, list) else (default,), **said)


class MacosSettings:
    noun = "setting"

    def __init__(self, runner: Runner) -> None:
        self._runner = runner
        self._known = known()
        self._unsure: dict[str, str] = {}  # what the last read couldn't tell, by the name of an item or a group

    def read(self) -> list[Item]:
        self._unsure = {}
        return [
            item
            for domain in self._known
            for name, value in self._changed(domain).items()
            for item in _items(domain, name, value)
        ]

    def _changed(self, domain: str) -> dict[str, object]:
        """The settings of a domain that somebody chose."""
        try:
            here = preferences.read(self._runner, _bare(domain), this_mac_only=domain.startswith(ONE_MAC))
        except preferences.Protected as e:
            self._unsure[f"{KIND} {domain}"] = str(e)
            return {}
        changed: dict[str, object] = {}
        for name, setting in self._names(domain, here):
            try:
                value = _chosen(setting, _at(here, name), here)
            except KitrollError as e:
                self._unsure[f"{KIND} {domain} {name}"] = str(e)
                continue
            if value is not None:
                changed[name] = _without_home(setting.kind, value)
        if changed.get(AUTO):
            changed.pop(DARK, None)  # macOS turns it on and off itself then, twice a day
        elif DARK in changed:
            changed[AUTO] = False  # said too, or a Mac on auto would stay on it
        if GROUPS in changed and changed.get(ORDER) == "name":
            del changed[ORDER]  # Finder sets it itself then
        profiles, default = changed.get(nested.PROFILES), here.get(nested.DEFAULT_PROFILE)
        if isinstance(profiles, dict) and isinstance(default, str) and default in profiles:
            changed[nested.DEFAULT_PROFILE] = default  # said too, or a Mac with Apple's other default would stay on it
        return changed

    def _names(self, domain: str, here: Mapping[str, Any]) -> Iterator[tuple[str, Setting]]:
        """The settings to look for in a domain. A * on the list stands for what this Mac has there."""
        for name, setting in self._known[domain].items():
            if "*" in name:
                yield from ((other, setting) for other in here if self._setting(domain, other) is setting)
            else:
                yield name, setting

    def _setting(self, domain: str, name: str) -> Setting | None:
        """What the list says about a setting, or None if it isn't there."""
        settings = self._known.get(domain, {})
        kinds = (setting for shape, setting in settings.items() if "*" in shape and fnmatch.fnmatchcase(name, shape))
        return settings.get(name) or next(kinds, None)

    def apply(self, items: Sequence[Item]) -> Iterator[Result]:
        domains: dict[str, list[Item]] = {}
        for item in items:
            domains.setdefault(_split(item)[0], []).append(item)
        restart = set()
        for domain, wanted in domains.items():
            one_mac = domain.startswith(ONE_MAC)
            try:
                here = preferences.read(self._runner, _bare(domain), this_mac_only=one_mac)
                settings = {
                    name: setting for _, name in map(_split, wanted) if (setting := self._setting(domain, name))
                }
                new, missing = _with_items(settings, here, wanted)
                values = {name: value for name, value in new.items() if name not in here or here[name] != value}
                if values:
                    preferences.write(self._runner, _bare(domain), values, this_mac_only=one_mac)
            except KitrollError as e:
                yield from (Result(item.name, e) for item in wanted)
                continue
            for item in wanted:
                setting = settings[_split(item)[1]]
                if _path(item)[0] in values:
                    restart.add(setting.restart)
                yield Result(item.name, missing.get(item.name), sign_out=setting.sign_out)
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
                setting = self._setting(domain, name)
                typed = _typed(value, setting.type) if setting else value
                if typed is None or isinstance(typed, dict):
                    raise KitrollError(
                        f"{path}: {toml_file.quote_key(name)} in [{toml_file.quote_key(domain)}] has a value of "
                        "another type than the setting"
                    )
                items += _items(domain, name, typed, step="" if setting else NOT_KNOWN)
        for path in _data_files(folder):
            domain, name = path.parent.name, path.stem
            setting = self._setting(domain, name)
            entries = preferences.from_xml(self._runner, path)
            items += _items(domain, name, entries, step="" if setting and setting.type is dict else NOT_KNOWN)
        return items

    def store(self, folder: Path, items: Sequence[Item]) -> None:
        tables: dict[str, dict[str, object]] = {}
        data: dict[Path, dict[str, object]] = {}
        for item in items:
            domain, name = _split(item)
            if isinstance(item.value, Entry):
                path = folder / DATA / domain / f"{name}.plist"
                data.setdefault(path, {})[item.value.key] = item.value.value
            else:
                tables.setdefault(domain, {})[name] = item.value
        for path in set(_data_files(folder)) - data.keys():
            path.unlink()
        for path, entries in data.items():
            files.replace(path, preferences.to_xml(self._runner, entries), 0o644)
        notes = {domain: {name: s.about for name, s in settings.items()} for domain, settings in self._known.items()}
        files.replace_or_remove(folder / FILE, toml_file.dump(tables, notes))

    def gaps(self) -> Mapping[str, str]:
        return self._unsure

    def why_unsure(self, item: Item) -> str | None:
        return self._unsure.get(f"{item.group} {_split(item)[1]}") or self._unsure.get(item.group)

    def needs_first(self, item: Item) -> None:
        return None


def _items(domain: str, name: str, value: object, step: str = "") -> list[Item]:
    """The items of a setting: one for each thing in a dictionary, and else one."""
    group = f"{KIND} {domain}"
    if isinstance(value, dict):
        return [
            Item(f"{group} {name} {_shown(key)}", Entry(name, key, part, nested.counts(part)), "", group, step)
            for key, part in value.items()
        ]
    return [Item(f"{group} {name}", value, "" if isinstance(value, list) else on_screen(value), group, step)]


def _shown(key: str) -> str:
    """The name of one thing in a setting. The key for an item in a menu can have the names of its menus too, each after
    an escape character."""
    return re.sub(r"[\x00-\x1f\x7f]+", "->", key).removeprefix("->")


def _data_files(folder: Path) -> list[Path]:
    return sorted((folder / DATA).glob("*/*.plist"))


def _split(item: Item) -> tuple[str, str]:
    """The domain and the name of a setting. Both can have spaces."""
    name = item.value.setting if isinstance(item.value, Entry) else item.name.removeprefix(f"{item.group} ")
    return item.group.removeprefix(f"{KIND} "), name


def _path(item: Item) -> list[str]:
    """Where an item is in its domain. In a name on the list, what is after a / is in the dictionary before it."""
    name = _split(item)[1]
    return [name, item.value.key] if isinstance(item.value, Entry) else name.split("/")


def _at(here: Mapping[str, Any], name: str) -> Any:
    """The value of a setting, or None if this Mac has none."""
    value: Any = here
    for key in name.split("/"):
        value = value.get(key) if isinstance(value, dict) else None
    return value


def _with_items(
    settings: Mapping[str, Setting], here: Mapping[str, Any], items: Sequence[Item]
) -> tuple[Mapping[str, Any], dict[str, KitrollError]]:
    """The settings of a domain with these items set, and what couldn't be, by the name of the item."""
    problems = {}
    for item in items:
        kind = settings[_split(item)[1]].kind
        value = _with_home(kind, item.value.value if isinstance(item.value, Entry) else item.value)
        if kind in DOCK:
            value, missing = nested.with_dock_tiles(here, _split(item)[1], value)
            if missing:
                problems[item.name] = KitrollError(
                    f"some of the {kind} aren't on this Mac, so the Dock has only the others. {DOCK[kind]} them, and "
                    "run kitroll apply again",
                    unlogged=f": {', '.join(Path(app).stem for app in missing)}",
                )
        if kind in nested.LISTED:
            name = _split(item)[1]
            here = {**here, name: nested.with_one(kind, here.get(name), value)}
        else:
            here = _with(here, _path(item), value)
    return here, problems


def _with(here: Any, path: Sequence[str], value: object) -> dict[str, Any]:
    """A dictionary with the value at this place in it. What else is there stays: macOS only replaces it as a whole."""
    first, *rest = path
    here = here if isinstance(here, dict) else {}
    new = _with(here.get(first), rest, value) if rest else nested.with_own_picture(value, here.get(first))
    return {**here, first: new}


def _bare(domain: str) -> str:
    """A domain as the program defaults calls it."""
    return domain.removeprefix(ONE_MAC)


def _chosen(setting: Setting, value: object, here: Mapping[str, Any]) -> object | None:
    """What somebody chose of a setting. None if nobody did. Raises a KitrollError if that can't be told."""
    if value is None:
        return None
    if setting.kind in nested.KINDS:
        return nested.chosen(setting.kind, value, here)
    typed = _typed(value, setting.type)
    if typed is None:
        raise KitrollError("this Mac has a value that kitroll doesn't understand. Set it again, or add it to skip")
    return None if typed in setting.defaults else typed


def _typed(value: object, wanted: type) -> object | None:
    """A value as the type of its setting, or None if it can't be. macOS takes 1, 1.0, true and the text YES for the
    same, and any of them can be there, depending on what wrote it."""
    if wanted is str:
        return value if isinstance(value, str) else None
    if wanted in (list, dict):  # a dictionary isn't in settings.toml
        is_right = wanted is list and isinstance(value, list) and all(isinstance(part, str) for part in value)
        return value if is_right else None
    if isinstance(value, str):
        value = WORDS.get(value.lower(), value)
    if not isinstance(value, str | int | float):
        return None
    try:
        number = float(value)
    except ValueError:
        return None
    return None if wanted is int and not number.is_integer() else wanted(number)


def _without_home(kind: str, value: object) -> Any:
    """A path in the home folder with ~ in its place, since the account can have another name on another Mac."""
    return _swapped(kind, value, _homes())


def _with_home(kind: str, value: object) -> Any:
    return _swapped(kind, value, [(short, home) for home, short in _homes()])


def _homes() -> list[tuple[str, str]]:
    """The home folder as a path and as a URL, which Finder uses, each with what is saved for it."""
    return [(str(preferences.HOME), "~"), (preferences.HOME.as_uri(), "file://~")]


def _swapped(kind: str, value: object, starts: Sequence[tuple[str, str]]) -> object:
    """Only for what is a path. In any other text, a ~ can be part of a name, or what a key types."""
    if isinstance(value, dict):
        return {key: _swapped("path" if key == nested.COMMAND else kind, v, starts) for key, v in value.items()}
    if isinstance(value, list):
        return [_swapped(kind, part, starts) for part in value]
    if isinstance(value, str) and kind in ("path", *DOCK):
        for old, new in starts:
            if value == old or value.startswith(f"{old}/"):
                return new + value.removeprefix(old)
    return value
