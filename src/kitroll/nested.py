"""What somebody chose in the macOS settings that hold several things: the Dock's apps and folders, keyboard shortcuts,
input sources, modifier keys and Terminal's profiles. macOS puts things in them by itself, so there is no single default
to compare with. What macOS starts with is in Apple's own files, and what isn't from there is somebody's choice.

If Apple's files aren't as this version of kitroll knows them, nothing can tell the two apart, and chosen says so."""

import contextlib
import itertools
import plistlib
from collections import defaultdict
from collections.abc import Callable, Iterator, Mapping, Sequence
from pathlib import Path
from typing import Any
from urllib.parse import unquote
from xml.parsers.expat import ExpatError

from kitroll import preferences
from kitroll.errors import KitrollError

# Where Apple keeps what macOS starts with
DOCK = Path("/System/Library/CoreServices/Dock.app/Contents/Resources")
KEYBOARD = Path("/System/Library/ExtensionKit/Extensions/KeyboardSettings.appex/Contents/Resources")
NEW_ACCOUNTS = Path("/Library/User Template")
TERMINAL = Path("/System/Applications/Utilities/Terminal.app/Contents/Resources/Initial Settings")

APPS, FOLDERS, RECENT = "persistent-apps", "persistent-others", "recent-apps"  # the parts of the Dock
DEFAULT_PROFILE, PROFILES = "Default Window Settings", "Window Settings"
VERSION = "ProfileCurrentVersion"  # Terminal's own note in a profile. It goes up with an update
COMMAND = "CommandString"  # what a profile runs: the only text in it that can start with a path
PICTURE = "BackgroundImageBookmark"  # finds a file on this Mac's disk, and on no other

SPACE = "spacer-tile"  # how the Dock's names for its spaces end: that, small-spacer-tile and flex-spacer-tile
NO_KEY = 65535
SHIFT, OPTION = 0x20000, 0x80000
# macOS adds these to the arrow and function keys, but not everywhere: from the fn key, and from the numeric keypad
NOT_PRESSED = 0x800000 | 0x200000
MODIFIER = "HIDKeyboardModifierMappingSrc"  # which modifier key it is
APPLES_KEYS = "Apple's keys"  # what a shortcut has that is on, and doesn't say with which keys


def chosen(kind: str, value: Any, here: Mapping[str, Any]) -> object:
    """What somebody chose of a setting, by its type on the list: a list, or a dictionary with only that. None if it is
    all as macOS made it. here has all settings of its domain. Raises a KitrollError if that can't be told."""
    try:
        return KINDS[kind](value, here)
    except (OSError, LookupError, TypeError, ValueError, AttributeError, ExpatError):
        # Without the cause, which can quote a value
        raise KitrollError(
            "kitroll can't tell what was chosen here, since this Mac's value or Apple's own files aren't as this "
            "version of kitroll knows them. Update kitroll, or add it to skip"
        ) from None


def _plist(path: Path) -> Any:
    return plistlib.loads(path.read_bytes())


# The Dock's apps and folders


def dock_apps(tiles: list[Any], _: Mapping[str, Any]) -> list[str] | None:
    """The path of each app, and what the Dock calls a space between them."""
    apps = [_app(tile) for tile in tiles]
    return None if _made_by_macos(tiles, apps) else apps


def dock_folders(tiles: list[Any], _: Mapping[str, Any]) -> list[str] | None:
    """The path of each folder and file on the Dock's right side. None if they are the ones that a new account has."""
    apples = [tile["tile-data"]["home directory relative"] for tile in _plist(DOCK / "default.plist")[FOLDERS]]
    folders = [_app(tile) for tile in tiles]
    return None if folders == [path.replace("~", str(preferences.HOME), 1) for path in apples] else folders


def with_dock_tiles(here: Mapping[str, Any], part: str, wanted: Sequence[str]) -> tuple[list[Any], list[str]]:
    """The tiles for these apps or folders in a part of the Dock, and those that aren't on this Mac, which are left out.
    A tile that is here already stays as it is, but for its number."""
    have = defaultdict[str, list[Any]](list)
    for tile in here.get(part, []):
        with contextlib.suppress(LookupError, TypeError, ValueError, AttributeError):
            have[_app(tile)].append(tile)
    tiles, missing = [], []
    for app in wanted:
        if have[app]:
            tiles.append(have[app].pop(0))
        elif app.endswith(SPACE):
            tiles.append({"tile-type": app, "tile-data": {}})
        elif Path(app).exists():
            # 0 is a path. The Dock makes a URL of it, and adds the rest
            place = {"_CFURLString": app, "_CFURLStringType": 0}
            kind = "directory-tile" if part == FOLDERS and Path(app).is_dir() else "file-tile"
            tiles.append({"tile-type": kind, "tile-data": {"file-data": place}})
        else:
            missing.append(app)
    taken = {tile.get("GUID") for other in {APPS, FOLDERS, RECENT} - {part} for tile in here.get(other, [])}
    # In steps of two, so that they never look like the ones that macOS numbered. The Dock's own numbers start at 50
    numbers = (number for number in itertools.count(51, 2) if number not in taken)
    return [{**tile, "GUID": number} for tile, number in zip(tiles, numbers, strict=False)], missing


def _app(tile: Any) -> str:
    kind: str = tile.get("tile-type", "file-tile")  # Apple's list doesn't say it
    if kind.endswith(SPACE):
        return kind
    if kind not in ("file-tile", "directory-tile"):
        raise ValueError
    place: str = tile["tile-data"]["file-data"]["_CFURLString"]
    if place.startswith("file://"):
        place = unquote(place.removeprefix("file://"))
    place = place.rstrip("/") or "/"  # the startup disk is only a /
    # Safari is on a disk of its own, which macOS also shows in a shorter place. Apple's list has that one
    return place.replace("/System/Volumes/Preboot/Cryptexes/", "/System/Cryptexes/")


def _made_by_macos(tiles: list[Any], apps: list[str]) -> bool:
    """Whether nobody changed the Dock's apps.

    The Dock numbers its tiles as it makes them, so the ones a new Mac starts with have numbers that follow each other.
    An app that somebody took out leaves a gap, a moved one is out of order, and an added one has a number from another
    time. At the ends a gap doesn't show, so there it has to be the app that Apple's list has. An update of macOS
    replaces an app in its place, and may add some, which Apple's files name."""
    apples = [_app(tile) for tile in _plist(DOCK / "default.plist")[APPS]]
    added = {new["path"] for new in _plist(DOCK / "com.apple.dockfixup.plist")["add-app"]}
    added_ids = _plist(DOCK / "DockAutoAddLocation.plist").keys()
    first: list[str] = []
    for tile, app in zip(tiles, apps, strict=True):
        owner = tile.get("tile-data", {}).get("bundle-identifier", "")
        if tile.get("GUID") == tiles[0].get("GUID", 0) + len(first) and owner.startswith("com.apple."):
            first.append(app)
        elif app not in added and owner not in added_ids:
            return False
    return [first[0], first[-1]] == [apples[0], apples[-1]] if first else False


# Keyboard shortcuts


def shortcuts(entries: dict[str, Any], _: Mapping[str, Any]) -> dict[str, object]:
    """The shortcuts that do something else than macOS starts with, by Apple's number for each. One that Apple's table
    doesn't have is left out: nothing says what it starts with."""
    defaults = _apples_shortcuts()
    for path in NEW_ACCOUNTS.glob("*/Library/Preferences/com.apple.symbolichotkeys.plist"):
        # In some languages, a new account starts with a few that differ from the table. It gets all entries of a file
        start = _plist(path)["AppleSymbolicHotKeys"]
        if start.keys() <= entries.keys():
            for number in start.keys() & defaults.keys():
                defaults[number].add(_pressed(start[number]))
    return {
        number: entry
        for number, entry in entries.items()
        if number in defaults and _pressed(entry) not in defaults[number]
    }


def _apples_shortcuts() -> dict[str, set[object]]:
    """What each shortcut in Apple's table can start with, in any language."""
    found = defaultdict[str, set[object]](set)
    for path in KEYBOARD.glob("*.lproj/DefaultShortcutsTable.xml"):
        for row in _rows(_plist(path)):
            # Apple's spelling. The other two are the same shortcut with one more key, such as Shift to do it slowly
            for name, more in (("sybmolichotkey", 0), ("slow_sybmolichotkey", SHIFT), ("prefs_sybmolichotkey", OPTION)):
                if name in row:
                    keys = _keys(row.get("charKey", NO_KEY), row.get("key", NO_KEY), row["modifier"] | more)
                    is_on = row.get("enabled", True) or keys is None
                    found[str(row[name])] |= {keys, APPLES_KEYS} if is_on else {None}
    if not found:
        raise LookupError
    # These are off, but Apple's tables don't say so: one for each Space, and handwriting on the trackpad
    for row in _rows(_plist(KEYBOARD / "DefaultSpacesShortcuts.xml")):
        found[str(row["sybmolichotkey"])] = {None}
    found["156"] = {None}
    # macOS turns these on and off by itself, with the second input source
    for number in ("60", "61"):
        found[number].add(None)
    return dict(found)


def _rows(table: Any) -> Iterator[dict[str, Any]]:
    """Every shortcut in Apple's table, however deep it is."""
    if isinstance(table, dict):
        if "sybmolichotkey" in table:
            yield table
        table = list(table.values())
    if isinstance(table, list):
        for part in table:
            yield from _rows(part)


def _pressed(entry: Any) -> object:
    """The keys of a shortcut, or None if it is off or has none."""
    if not entry["enabled"]:
        return None
    if "value" not in entry:
        return APPLES_KEYS
    kind, parameters = entry["value"]["type"], entry["value"]["parameters"]
    return _keys(*parameters) if kind == "standard" else (kind, *parameters)


def _keys(character: float, key: float, modifiers: float) -> object:
    if key == character == NO_KEY:
        return None
    # The character says nothing new if there is a key, and isn't always there
    return (None if key != NO_KEY else character, key, int(modifiers) & ~NOT_PRESSED)


def menu_items(titles: dict[str, Any], _: Mapping[str, Any]) -> dict[str, object]:
    """The shortcuts for a menu item. macOS has none by itself."""
    if not all(isinstance(keys, str) for keys in titles.values()):
        raise ValueError
    return dict(titles)


# What macOS has as a list, and each thing in it stands for itself


def input_sources(sources: list[Any], _: Mapping[str, Any]) -> dict[str, object]:
    """The keyboards and input methods, by their names. The other sources are macOS's own, such as the one for emoji."""
    return {_source(source): source for source in sources if source["InputSourceKind"] != "Non Keyboard Input Method"}


def _source(source: Any) -> str:
    # An input method has an entry for itself, and one for each of its ways to type
    name: str = source.get("Input Mode") or source.get("KeyboardLayout Name") or source["Bundle ID"]
    return name


def modifier_keys(pairs: list[Any], _: Mapping[str, Any]) -> dict[str, object]:
    """The modifier keys of a keyboard that do what another one does, by Apple's number for each."""
    return {_modifier(pair): pair for pair in pairs if pair[MODIFIER] != pair["HIDKeyboardModifierMappingDst"]}


def _modifier(pair: Any) -> str:
    return str(pair[MODIFIER])


def one(kind: str, here: list[Any], wanted: str) -> Any:
    """What a list has by this name. None if there is nothing."""
    for each in here:
        with contextlib.suppress(LookupError, TypeError, ValueError, AttributeError):
            if LISTED[kind](each) == wanted:
                return each
    return None


def with_one(kind: str, here: Any, wanted: object) -> list[Any]:
    """The list that this Mac has, with this in it, in place of the one with the same name."""
    name, new = LISTED[kind], []
    for one in here if isinstance(here, list) else []:
        with contextlib.suppress(LookupError, TypeError, ValueError, AttributeError):
            one = wanted if name(one) == name(wanted) else one
        new.append(one)
    return new if wanted in new else [*new, wanted]


# Terminal's profiles


def profiles(here: dict[str, Any], settings: Mapping[str, Any]) -> dict[str, object]:
    """The profiles that aren't Apple's, and the default one if it is Apple's and was changed."""
    apples = {profile["name"]: counts(profile) for profile in map(_plist, TERMINAL.glob("*.terminal"))}
    if not apples:
        raise LookupError
    default = settings.get(DEFAULT_PROFILE)
    return {
        name: {key: value for key, value in profile.items() if key != PICTURE}
        for name, profile in here.items()
        if name not in apples or (name == default and counts(profile) != apples[name])
    }


def with_own_picture(profile: object, here: object) -> object:
    """A profile to set, with the background picture that it has on this Mac."""
    if isinstance(profile, dict) and isinstance(here, dict) and PICTURE in here:
        return {PICTURE: here[PICTURE], **profile}
    return profile


def counts(value: object) -> object:
    """What makes a value another one. A color or a font in a profile is a property list of its own, and Terminal writes
    the same one in more than one order."""
    if isinstance(value, dict):
        return {key: counts(part) for key, part in value.items() if key not in (VERSION, PICTURE)}
    if isinstance(value, bytes) and value.startswith(b"bplist00"):
        with contextlib.suppress(ValueError):
            return plistlib.loads(value)
    return value


KINDS: dict[str, Callable[[Any, Mapping[str, Any]], object]] = {
    "apps": dock_apps,
    "folders": dock_folders,
    "shortcuts": shortcuts,
    "menu items": menu_items,
    "profiles": profiles,
    "input sources": input_sources,
    "modifier keys": modifier_keys,
}
# The ones that macOS has as a list, and the name of a thing in it
LISTED: dict[str, Callable[[Any], str]] = {"input sources": _source, "modifier keys": _modifier}
