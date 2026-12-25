"""settings.toml and data/ in a Mac's folder. Two parts share them: the settings of macOS (macos_settings.py), and those
of the apps that aren't Apple's. Each loads and stores only its own, and leaves what the other has there as it is.

In settings.toml, a table has the settings of one domain. What doesn't fit there is in a property list under data/."""

import re
from collections.abc import Collection, Mapping, Sequence
from pathlib import Path
from typing import Any

from kitroll import files, preferences, toml_file
from kitroll.errors import KitrollError
from kitroll.runner import Runner

FILE, DATA = "settings.toml", "data"
# An app can say that it has any identifier, and this one becomes the name of a file or a folder in data/, and a domain
# for the program defaults. That takes one with a / for a path, and -g and .GlobalPreferences for the settings that all
# apps share
IDENTIFIER = re.compile(r"[A-Za-z0-9][\w.-]*", re.ASCII)
ONE_MAC = "currentHost "  # in front of a domain, for the settings that macOS keeps for one Mac only


def is_apples(domain: str) -> bool:
    """Whether the settings of a domain are for the part with macOS's own. All others are an app's, and the domain is
    the app's identifier."""
    domain = domain.removeprefix(ONE_MAC)
    return domain == "NSGlobalDomain" or domain.startswith("com.apple.")


def without_home(value: object) -> Any:
    """A value with ~ in the place of the home folder, since the account can have another name on another Mac. Only
    where a text is a path in it, also in a list or in a dictionary."""
    return _swapped(value, _homes())


def with_home(value: object) -> Any:
    """The opposite of without_home."""
    return _swapped(value, [(short, home) for home, short in _homes()])


def _homes() -> list[tuple[str, str]]:
    """The home folder as a path and as a URL, which Finder and many apps use, each with what is saved for it."""
    return [(str(preferences.HOME), "~"), (preferences.HOME.as_uri(), "file://~")]


def _swapped(value: object, starts: Sequence[tuple[str, str]]) -> object:
    if isinstance(value, dict):
        return {key: _swapped(part, starts) for key, part in value.items()}
    if isinstance(value, list):
        return [_swapped(part, starts) for part in value]
    if isinstance(value, str):
        for old, new in starts:
            if value == old or value.startswith(f"{old}/"):
                return new + value.removeprefix(old)
    return value


def load_tables(folder: Path, *, apples: bool) -> dict[str, dict[str, Any]]:
    """What settings.toml has for one of the two parts, by domain."""
    path = folder / FILE
    tables = {name: table for name, table in (toml_file.read(path) or {}).items() if is_apples(name) is apples}
    for name, table in tables.items():
        if not isinstance(table, dict):
            raise KitrollError(f"{path}: {toml_file.quote_key(name)} must be a table")
    return tables


def store_tables(
    folder: Path,
    tables: Mapping[str, Mapping[str, object]],
    notes: Mapping[str, Mapping[str, str]] | None = None,
    *,
    apples: bool,
) -> None:
    """Make these the only tables of one of the two parts. notes has the comment after a setting."""
    path = folder / FILE
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    new = toml_file.with_tables(text, lambda name: is_apples(name) is apples, tables, notes)
    files.replace_or_remove(path, new)


def store_data(runner: Runner, old: Collection[Path], new: Mapping[Path, Mapping[str, object]]) -> None:
    """Write these property lists in the place of the old ones."""
    for path in set(old) - new.keys():
        path.unlink()
    for path, settings in new.items():
        files.replace(path, preferences.to_xml(runner, settings), 0o644)


def load_apps(runner: Runner, folder: Path) -> dict[str, dict[str, Any]]:
    """The settings of every app that isn't Apple's: by the app's identifier, and then by name."""
    apps = load_tables(folder, apples=False)
    for path in _app_files(folder):
        apps.setdefault(path.stem, {}).update(preferences.from_xml(runner, path))
    return apps


def store_apps(runner: Runner, folder: Path, apps: Mapping[str, Mapping[str, object]]) -> None:
    """Make these the only settings of apps that aren't Apple's, as load_apps has them. What doesn't fit in
    settings.toml goes in one property list for each app. Not one for each setting, since the name of one can have any
    character in it."""
    tables: dict[str, dict[str, object]] = {}
    data: dict[Path, dict[str, object]] = {}
    for app, settings in apps.items():
        for name, value in settings.items():
            if toml_file.fits(value):
                tables.setdefault(app, {})[name] = value
            else:
                data.setdefault(folder / DATA / f"{app}.plist", {})[name] = value
    store_data(runner, _app_files(folder), data)
    store_tables(folder, tables, apples=False)


def _app_files(folder: Path) -> list[Path]:
    return sorted(path for path in (folder / DATA).glob("*.plist") if not is_apples(path.stem))
