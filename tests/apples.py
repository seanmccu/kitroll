"""Small versions of the files in which Apple keeps what macOS starts with, so that no test depends on the macOS it runs
on, and what a new Mac has from them."""

import plistlib
from pathlib import Path
from typing import Any

import pytest

from kitroll import nested

APPS = (
    "/System/Applications/Apps.app",
    "/System/Cryptexes/App/System/Applications/Safari.app",
    "/System/Applications/Mail.app",
    "/System/Applications/Photos.app",
    "/Applications/Keynote.app",
    "/System/Applications/App Store.app",
    "/System/Applications/System Settings.app",
)
ADDED = "/System/Applications/Maps.app"  # what an update adds
CONTROL, COMMAND, FN = 0x40000, 0x100000, 0x800000
# The numbers of a few shortcuts: Mission Control has a slow one too
MISSION_CONTROL, SLOWLY, SCREENSHOT, ZOOM, SPACE_1, INPUT_SOURCE, DICTATION = "32", "34", "28", "15", "118", "60", "164"
NEXT_INPUT_SOURCE, HANDWRITING = "61", "156"


def color(red: float, *, turned: bool = False) -> bytes:
    """A color as a profile has it. Turned, it is the same one with its keys in another order."""
    parts = {"$version": 100000, "$objects": ["$null", {"NSRGB": f"{red} 0 0".encode()}], "$top": {"root": 1}}
    if turned:
        parts = dict(reversed(parts.items()))
    return plistlib.dumps(parts, fmt=plistlib.FMT_BINARY, sort_keys=False)


PROFILES: dict[str, dict[str, Any]] = {
    "Basic": {"name": "Basic", "type": "Window Settings", "ProfileCurrentVersion": 2.01},
    "Clear Dark": {"name": "Clear Dark", "type": "Window Settings", "BackgroundColor": color(0.1)},
    "Pro": {"name": "Pro", "type": "Window Settings", "BackgroundColor": color(0.2), "columnCount": 80},
}


def install(folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Make the files, and have kitroll take them for Apple's."""
    for name in ("DOCK", "KEYBOARD", "NEW_ACCOUNTS", "TERMINAL"):
        monkeypatch.setattr(nested, name, folder / name)
    apps = [{"tile-data": {"file-data": {"_CFURLString": app, "_CFURLStringType": 0}}} for app in APPS]
    downloads = {"tile-data": {"home directory relative": "~/Downloads", "showas": 1}, "tile-type": "directory-tile"}
    write(nested.DOCK / "default.plist", {"persistent-apps": apps, "persistent-others": [downloads]})
    write(nested.DOCK / "com.apple.dockfixup.plist", {"add-app": [{"path": ADDED, "version": "10.9"}]})
    write(nested.DOCK / "DockAutoAddLocation.plist", {"com.apple.ScreenContinuity": {"before": "com.apple.AppStore"}})
    windows = [
        {"sybmolichotkey": 32, "slow_sybmolichotkey": 34, "key": 126, "modifier": CONTROL},
        {"sybmolichotkey": 175, "key": 65535, "modifier": 0},
    ]
    others = [
        {"sybmolichotkey": 28, "charKey": 51, "key": 20, "modifier": COMMAND},
        {"sybmolichotkey": 60, "charKey": 32, "key": 49, "modifier": CONTROL},
        {"sybmolichotkey": 61, "charKey": 32, "key": 49, "modifier": CONTROL | 0x80000},
        {"sybmolichotkey": 156, "charKey": 65535, "key": 36, "modifier": CONTROL | 0x20000},
        {"elements": [{"sybmolichotkey": 15, "charKey": 56, "key": 28, "modifier": COMMAND, "enabled": False}]},
    ]
    write(nested.KEYBOARD / "en.lproj/DefaultShortcutsTable.xml", [{"elements": windows}, {"elements": others}])
    space = {"sybmolichotkey": 118, "key": 18, "modifier": CONTROL}
    write(nested.KEYBOARD / "DefaultSpacesShortcuts.xml", [space])
    for language, start in {"English": new_shortcuts(), "fi": finnish_shortcuts()}.items():
        path = nested.NEW_ACCOUNTS / f"{language}.lproj/Library/Preferences/com.apple.symbolichotkeys.plist"
        write(path, {"AppleSymbolicHotKeys": start})
    for name, profile in PROFILES.items():
        write(nested.TERMINAL / f"{name}.terminal", profile)


def write(path: Path, content: dict[str, Any] | list[Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(plistlib.dumps(content))


def tile(app: str, number: int, **more: object) -> dict[str, Any]:
    """An app in the Dock, as the Dock has it: with a URL, and more that it finds out itself."""
    place = "/System/Volumes/Preboot" + app.removeprefix("/System") if "/Cryptexes/" in app else app
    data = {
        "file-data": {"_CFURLString": f"{Path(place).as_uri()}/", "_CFURLStringType": 15},
        "bundle-identifier": f"com.apple.{Path(app).stem}" if app in (*APPS, ADDED) else "com.example.app",
        "book": b"where it is on this disk",
    }
    return {"GUID": number, "tile-type": "file-tile", "tile-data": data, **more}


def new_dock() -> list[dict[str, Any]]:
    """The apps in the Dock of a new Mac, which has no Keynote."""
    return [tile(app, 3000 + number) for number, app in enumerate(app for app in APPS if "Keynote" not in app)]


def folder(path: Path, number: int, **more: object) -> dict[str, Any]:
    """A folder on the Dock's right side. more is how it shows."""
    place = {"_CFURLString": f"{path.as_uri()}/", "_CFURLStringType": 15}
    return {"GUID": number, "tile-type": "directory-tile", "tile-data": {"file-data": place, "showas": 1, **more}}


def new_folders(home: Path) -> list[dict[str, Any]]:
    """What a new Mac has on the Dock's right side."""
    return [folder(home / "Downloads", 3006)]


def shortcut(*parameters: int, on: bool = True, kind: str = "standard") -> dict[str, Any]:
    return {"enabled": on, "value": {"type": kind, "parameters": list(parameters)}}


def new_shortcuts() -> dict[str, Any]:
    """What a new account starts with."""
    return {
        ZOOM: {"enabled": False},
        INPUT_SOURCE: shortcut(32, 49, CONTROL, on=False),
        DICTATION: shortcut(CONTROL, 9223372036854775807, kind="modifier"),
    }


def finnish_shortcuts() -> dict[str, Any]:
    """What a new account in Finnish starts with. The one for the first Space is on there."""
    more = {SPACE_1: shortcut(65535, 18, CONTROL), "51": shortcut(39, 50, COMMAND)}
    return new_shortcuts() | {MISSION_CONTROL: shortcut(65535, 126, CONTROL)} | more


def new_profiles() -> dict[str, dict[str, Any]]:
    """Apple's profiles as Terminal has them, with its own version in each and the colors written its own way."""
    return {
        name: profile
        | {"ProfileCurrentVersion": 2.09}
        | ({"BackgroundColor": color(0.1 if name == "Clear Dark" else 0.2, turned=True)} if name != "Basic" else {})
        for name, profile in PROFILES.items()
    }
