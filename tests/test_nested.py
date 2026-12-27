"""The macOS settings that hold several things: what counts as somebody's choice, what is in a Mac's folder, and what a
restore makes of what is there. With a stand-in for defaults, and small versions of Apple's files."""

from pathlib import Path
from typing import Any

import apples
import defaults
import pytest
from accounts import Account, restore, save, to_do
from apples import APPS, COMMAND, CONTROL, FN, new_dock, new_folders, new_profiles, new_shortcuts, shortcut, tile

from kitroll import nested, preferences
from kitroll.compare import compare, gaps
from kitroll.errors import KitrollError
from kitroll.macos_settings import MacosSettings
from kitroll.parts import NOT_KNOWN

DOCK, KEYS, TERMINAL, FINDER, GLOBAL = (
    "com.apple.dock",
    "com.apple.symbolichotkeys",
    "com.apple.Terminal",
    "com.apple.finder",
    "NSGlobalDomain",
)
DEFAULT = "Default Window Settings"
SOURCES = "com.apple.HIToolbox"
EMOJI = {"Bundle ID": "com.apple.CharacterPaletteIM", "InputSourceKind": "Non Keyboard Input Method"}


@pytest.fixture
def mac(tmp_path: Path) -> Account:
    """A Mac that nobody changed."""
    mac = Account(tmp_path)
    renew(mac)
    return mac


def renew(mac: Account) -> None:
    mac.set(DOCK, {"persistent-apps": new_dock(), "persistent-others": new_folders(mac.home), "recent-apps": []})
    mac.set(KEYS, {"AppleSymbolicHotKeys": new_shortcuts()})
    mac.set(
        TERMINAL, {"Window Settings": new_profiles(), DEFAULT: "Clear Dark", "Startup Window Settings": "Clear Dark"}
    )
    mac.set(FINDER, {"DesktopViewSettings": {"IconViewSettings": {"iconSize": 64, "gridOffsetX": 0.0}}})
    mac.set(GLOBAL, {})
    mac.set(SOURCES, {"AppleEnabledInputSources": [EMOJI]})


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    path = tmp_path / "desktop"
    path.mkdir()
    return path


def names(mac: Account) -> list[str]:
    return [item.name for item in MacosSettings(mac).read()]


def dock(mac: Account) -> list[str]:
    """The apps in the Dock, by their names, and its spaces."""
    tiles = mac.here(DOCK)["persistent-apps"]
    return [Path(app).stem for app in (nested._app(tile) for tile in tiles)]


def data(folder: Path, name: str) -> dict[str, Any]:
    return defaults.from_xml((folder / "data" / name).read_bytes())


def test_a_mac_that_nobody_changed_has_nothing_to_save(mac: Account, folder: Path) -> None:
    part = MacosSettings(mac)
    assert part.read() == [] and part.gaps() == {}
    assert save(mac, folder) == {} and list(folder.iterdir()) == []


# The Dock


def test_the_docks_apps_are_a_list_of_paths(mac: Account, folder: Path) -> None:
    installed(mac, "My App #1")
    tiles = new_dock()
    del tiles[2]
    tiles.insert(1, {"tile-type": "small-spacer-tile"})
    tiles.append(tile(str(mac.home / "Applications/My App #1.app"), 9000))
    mac.set(DOCK, {"persistent-apps": tiles})
    save(mac, folder)
    assert (folder / "settings.toml").read_text() == (
        '["com.apple.dock"]\n'
        'persistent-apps = ["/System/Applications/Apps.app", "small-spacer-tile", '
        '"/System/Cryptexes/App/System/Applications/Safari.app", "/System/Applications/Photos.app", '
        '"/System/Applications/App Store.app", "/System/Applications/System Settings.app", '
        '"~/Applications/My App #1.app"]  # the apps in the Dock, in their order\n'
    )
    # On another Mac, the tiles that are there keep what the Dock knows about them, and nothing else changes
    renew(mac)
    before = {tile["tile-data"]["bundle-identifier"]: tile for tile in new_dock()}
    results = restore(mac, folder)
    assert [result.problem for result in results.values()] == [None]
    now = mac.here(DOCK)
    assert dock(mac) == ["Apps", "small-spacer-tile", "Safari", "Photos", "App Store", "System Settings", "My App #1"]
    assert now["persistent-others"] == new_folders(mac.home) and mac.restarted == ["Dock"]
    for there in now["persistent-apps"]:
        owner = there["tile-data"].get("bundle-identifier")
        assert owner is None or there["tile-data"] == before[owner]["tile-data"]
    # No two have the same number, also not one of the folders
    numbers = [there["GUID"] for there in now["persistent-apps"]]
    assert len({*numbers, now["persistent-others"][0]["GUID"]}) == len(numbers) + 1
    assert to_do(mac, folder) == [] and save(mac, folder) == {}
    list(MacosSettings(mac).restore([]))
    assert mac.restarted == ["Dock"]


def installed(mac: Account, *apps: str) -> None:
    for app in apps:
        (mac.home / f"Applications/{app}.app").mkdir(parents=True)


@pytest.mark.parametrize(
    ("change", "is_chosen"),
    [
        ("nothing", False),
        ("an update added an app", False),
        ("an update added the last app", False),
        ("macOS put in an app with a place of its own", False),
        ("an update replaced an app in its place", False),
        ("an older macOS had another app of Apple's", False),
        ("the first is out", True),
        ("the last is out", True),
        ("one is out", True),
        ("two are out", True),
        ("one was moved", True),
        ("one of Apple's was added", True),
        ("another app was added", True),
        ("another tool made them all", True),
        ("they have no numbers", True),
        ("all are out", True),
    ],
)
def test_who_changed_the_dock(change: str, is_chosen: bool, mac: Account) -> None:
    tiles = new_dock()
    match change:
        case "an update added an app":
            tiles.insert(2, tile(apples.ADDED, 70))
        case "an update added the last app":
            tiles.append(tile(apples.ADDED, 70))
        case "macOS put in an app with a place of its own":
            mirroring = tile("/System/Applications/iPhone Mirroring.app", 70)
            mirroring["tile-data"]["bundle-identifier"] = "com.apple.ScreenContinuity"
            tiles.insert(4, mirroring)
        case "an update replaced an app in its place" | "an older macOS had another app of Apple's":
            path = "/System/Applications/Pictures.app" if "place" in change else "/Applications/Pages.app"
            tiles[3] = tile(path, tiles[3]["GUID"])
            tiles[3]["tile-data"]["bundle-identifier"] = "com.apple.Pictures"
        case "the first is out":
            del tiles[0]
        case "the last is out":
            del tiles[-1]
        case "one is out":
            del tiles[3]
        case "two are out":
            del tiles[1:3]
        case "one was moved":
            tiles.insert(1, tiles.pop(3))
        case "one of Apple's was added":
            tiles.insert(1, tile(APPS[4], 70))
        case "another app was added":
            tiles.append(tile("/Applications/Editor.app", 70))
        case "another tool made them all":
            tiles[2] = tile("/Applications/Editor.app", tiles[2]["GUID"])
        case "they have no numbers":
            tiles = [{key: value for key, value in tile.items() if key != "GUID"} for tile in tiles]
        case "all are out":
            tiles = []
    mac.set(DOCK, {"persistent-apps": tiles})
    assert names(mac) == ["setting com.apple.dock persistent-apps"] * is_chosen


def test_an_app_that_isnt_installed_waits_and_the_others_are_there(mac: Account, folder: Path) -> None:
    installed(mac, "Here", "Later")
    apps = [tile(str(mac.home / f"Applications/{name}.app"), 70 + 5 * n) for n, name in enumerate(["Later", "Here"])]
    mac.set(DOCK, {"persistent-apps": apps, "autohide": True})
    save(mac, folder)
    before = (folder / "settings.toml").read_text()
    renew(mac)
    (mac.home / "Applications/Later.app").rmdir()
    name = "setting com.apple.dock persistent-apps"
    results = restore(mac, folder)
    problem = results[name].problem
    assert problem and problem.unlogged == ": Later" and "Later" not in str(problem)
    assert results["setting com.apple.dock autohide"].problem is None
    assert dock(mac) == ["Here"] and mac.restarted == ["Dock"]
    # A save leaves the list as it is, and another restore has nothing to change until the app is there
    assert save(mac, folder, {name: "why"}) == {name: "why"} and (folder / "settings.toml").read_text() == before
    assert restore(mac, folder)[name].problem and mac.restarted == ["Dock"]
    installed(mac, "Later")
    assert restore(mac, folder)[name].problem is None
    assert dock(mac) == ["Later", "Here"] and mac.restarted == ["Dock", "Dock"] and to_do(mac, folder) == []


def test_a_restored_dock_never_looks_like_one_that_nobody_changed(mac: Account, folder: Path) -> None:
    """Such as when the folder has just what this Mac starts with, since the other one had one more app."""
    apps = ", ".join(f'"{app}"' for app in APPS if "Keynote" not in app)
    (folder / "settings.toml").write_text(f'["com.apple.dock"]\npersistent-apps = [{apps}]\n')
    # A folder with a number that isn't in the way of the new ones
    mac.set(DOCK, {"persistent-apps": new_dock(), "persistent-others": [apples.folder(mac.home / "Downloads", 9000)]})
    assert len(to_do(mac, folder)) == 1
    restore(mac, folder)
    assert to_do(mac, folder) == [] and names(mac) == ["setting com.apple.dock persistent-apps"]


def test_an_empty_dock_is_a_choice_too(mac: Account, folder: Path) -> None:
    mac.set(DOCK, {"persistent-apps": []})
    save(mac, folder)
    assert "persistent-apps = []  #" in (folder / "settings.toml").read_text()
    renew(mac)
    restore(mac, folder)
    assert dock(mac) == [] and to_do(mac, folder) == []


@pytest.mark.parametrize("odd", [{"tile-type": "url-tile", "tile-data": {}}, {"tile-type": "file-tile"}, "Mail", {}])
def test_a_tile_that_makes_no_sense_waits_and_is_named(odd: object, mac: Account, folder: Path) -> None:
    mac.set(DOCK, {"persistent-apps": new_dock()[:2]})
    save(mac, folder)
    mac.set(DOCK, {"persistent-apps": [*new_dock()[:2], odd]})
    name = "setting com.apple.dock persistent-apps"
    waiting = save(mac, folder)
    assert waiting.keys() == {name} and "can't tell what was chosen" in waiting[name]
    assert "persistent-apps" in (folder / "settings.toml").read_text()
    # A restore sets it right
    assert restore(mac, folder)[name].problem is None and dock(mac) == ["Apps", "Safari"]


# The Dock's right side


def test_the_folders_in_the_dock_are_a_list_of_paths(mac: Account, folder: Path) -> None:
    (mac.home / "Code").mkdir()
    (mac.home / "Notes.txt").touch()
    downloads = apples.folder(mac.home / "Downloads", 3006, showas=2)
    mine = [downloads, apples.folder(mac.home / "Code", 77), tile(str(mac.home / "Notes.txt"), 78)]
    mac.set(DOCK, {"persistent-apps": new_dock(), "persistent-others": mine})
    save(mac, folder)
    assert (folder / "settings.toml").read_text() == (
        '["com.apple.dock"]\n'
        'persistent-others = ["~/Downloads", "~/Code", "~/Notes.txt"]'
        "  # the folders and files on the Dock's right side\n"
    )
    renew(mac)
    # How a folder shows stays as this Mac has it
    here = [apples.folder(mac.home / "Downloads", 3006, showas=3)]
    mac.set(DOCK, {"persistent-apps": new_dock(), "persistent-others": here})
    results = restore(mac, folder)
    now = mac.here(DOCK)
    assert [result.problem for result in results.values()] == [None] and mac.restarted == ["Dock"]
    assert [there["tile-type"] for there in now["persistent-others"]] == ["directory-tile"] * 2 + ["file-tile"]
    assert now["persistent-others"][0]["tile-data"] == here[0]["tile-data"] and now["persistent-apps"] == new_dock()
    numbers = [there["GUID"] for name in ("persistent-apps", "persistent-others") for there in now[name]]
    assert len(set(numbers)) == len(numbers)
    assert to_do(mac, folder) == [] and save(mac, folder) == {}


def test_the_startup_disk_is_a_path_too(mac: Account, folder: Path) -> None:
    disk = apples.folder(Path("/"), 7)
    disk["tile-data"]["file-data"] = {"_CFURLString": "file:///", "_CFURLStringType": 15}
    mac.set(DOCK, {"persistent-others": [disk]})
    save(mac, folder)
    assert 'persistent-others = ["/"]' in (folder / "settings.toml").read_text()
    mac.set(DOCK, {"persistent-others": []})
    results = restore(mac, folder)
    (there,) = mac.here(DOCK)["persistent-others"]
    assert [result.problem for result in results.values()] == [None] and there["tile-type"] == "directory-tile"
    assert there["tile-data"]["file-data"]["_CFURLString"] == "/" and to_do(mac, folder) == []


def test_a_folder_that_isnt_there_waits(mac: Account, folder: Path) -> None:
    (folder / "settings.toml").write_text('["com.apple.dock"]\npersistent-others = ["~/Code", "~/Downloads"]\n')
    ((name, result),) = restore(mac, folder).items()
    assert name == "setting com.apple.dock persistent-others" and result.problem
    assert "some of the folders aren't on this Mac" in str(result.problem) and "Make them" in str(result.problem)


@pytest.mark.parametrize(
    ("here", "is_chosen"), [(["Downloads"], False), (["Documents"], True), (["Downloads", "Code"], True), ([], True)]
)
def test_a_new_mac_has_downloads_in_the_dock(here: list[str], is_chosen: bool, mac: Account) -> None:
    folders = [apples.folder(mac.home / name, number) for number, name in enumerate(here)]
    mac.set(DOCK, {"persistent-others": folders})
    assert names(mac) == ["setting com.apple.dock persistent-others"] * is_chosen


# Keyboard shortcuts


@pytest.mark.parametrize(
    ("number", "entry", "is_chosen"),
    [
        (apples.MISSION_CONTROL, {"enabled": True}, False),
        (apples.MISSION_CONTROL, shortcut(65535, 126, CONTROL), False),
        # macOS adds the fn key to an arrow, and the character isn't always there
        (apples.MISSION_CONTROL, shortcut(0, 126, CONTROL | FN), False),
        (apples.SLOWLY, shortcut(65535, 126, CONTROL | FN | 0x20000), False),
        (apples.SCREENSHOT, shortcut(51, 20, COMMAND), False),
        (apples.SCREENSHOT, {"enabled": 1}, False),
        (apples.ZOOM, {"enabled": 0}, False),
        (apples.ZOOM, shortcut(56, 28, COMMAND, on=False), False),
        # Without keys, it makes no difference whether it is on
        ("175", {"enabled": False}, False),
        ("175", {"enabled": True}, False),
        ("175", shortcut(65535, 65535, 0), False),
        # Off, though Apple's table doesn't say so
        (apples.SPACE_1, {"enabled": False}, False),
        (apples.HANDWRITING, {"enabled": False}, False),
        # macOS turns it on and off with the second input source
        (apples.INPUT_SOURCE, {"enabled": True}, False),
        (apples.INPUT_SOURCE, shortcut(32, 49, CONTROL), False),
        (apples.NEXT_INPUT_SOURCE, {"enabled": True}, False),
        (apples.NEXT_INPUT_SOURCE, {"enabled": False}, False),
        # Nothing says what macOS starts with
        (apples.DICTATION, {"enabled": False}, False),
        ("999", shortcut(65535, 18, CONTROL), False),
        (apples.MISSION_CONTROL, {"enabled": False}, True),
        (apples.MISSION_CONTROL, shortcut(65535, 126, CONTROL, on=False), True),
        (apples.MISSION_CONTROL, shortcut(65535, 125, CONTROL), True),
        (apples.MISSION_CONTROL, shortcut(65535, 126, COMMAND), True),
        (apples.MISSION_CONTROL, shortcut(4, 4, 0, kind="button"), True),
        (apples.SCREENSHOT, shortcut(51, 65535, COMMAND), True),
        (apples.ZOOM, {"enabled": True}, True),
        (apples.ZOOM, shortcut(56, 28, COMMAND), True),
        ("175", shortcut(65535, 18, CONTROL), True),
        (apples.SPACE_1, {"enabled": True}, True),
        (apples.SPACE_1, shortcut(65535, 18, CONTROL), True),
        (apples.HANDWRITING, {"enabled": True}, True),
        (apples.INPUT_SOURCE, shortcut(32, 49, COMMAND), True),
    ],
)
def test_a_shortcut_counts_if_it_does_something_else(
    number: str, entry: dict[str, Any], is_chosen: bool, mac: Account
) -> None:
    mac.set(KEYS, {"AppleSymbolicHotKeys": new_shortcuts() | {number: entry}})
    assert names(mac) == [f"setting com.apple.symbolichotkeys AppleSymbolicHotKeys {number}"] * is_chosen


def test_some_languages_start_with_other_shortcuts(mac: Account) -> None:
    """In Finnish, the one for the first Space is on. Another account that has it on chose it."""
    start = apples.finnish_shortcuts()
    mac.set(KEYS, {"AppleSymbolicHotKeys": start})
    assert names(mac) == []
    mac.set(KEYS, {"AppleSymbolicHotKeys": start | {apples.SPACE_1: shortcut(65535, 19, CONTROL)}})
    assert len(names(mac)) == 1
    del start["51"]
    mac.set(KEYS, {"AppleSymbolicHotKeys": start})
    assert len(names(mac)) == 1


def test_shortcuts_go_to_a_mac_with_some_of_its_own(mac: Account, folder: Path) -> None:
    mine = {apples.SPACE_1: shortcut(65535, 18, CONTROL), apples.MISSION_CONTROL: {"enabled": False}}
    mac.set(KEYS, {"AppleSymbolicHotKeys": new_shortcuts() | mine})
    mac.set(GLOBAL, {"NSUserKeyEquivalents": {"\x1bFile\x1bExport…": "@~e", "Zoom": "~/"}})
    save(mac, folder)
    assert names(mac) == [
        "setting NSGlobalDomain NSUserKeyEquivalents File->Export…",
        "setting NSGlobalDomain NSUserKeyEquivalents Zoom",
        "setting com.apple.symbolichotkeys AppleSymbolicHotKeys 118",
        "setting com.apple.symbolichotkeys AppleSymbolicHotKeys 32",
    ]
    assert not (folder / "settings.toml").exists()
    assert data(folder, "com.apple.symbolichotkeys/AppleSymbolicHotKeys.plist") == mine
    assert data(folder, "NSGlobalDomain/NSUserKeyEquivalents.plist") == {"\x1bFile\x1bExport…": "@~e", "Zoom": "~/"}

    other = {apples.SCREENSHOT: {"enabled": False}, apples.SPACE_1: {"enabled": False}}
    mac.set(KEYS, {"AppleSymbolicHotKeys": new_shortcuts() | other, "more": 1})
    mac.set(GLOBAL, {"NSUserKeyEquivalents": {"Minimize": "@m", "Zoom": "@z"}})
    results = restore(mac, folder)
    assert len(results) == 4 and not any(result.problem for result in results.values())
    assert mac.here(KEYS) == {"AppleSymbolicHotKeys": new_shortcuts() | other | mine, "more": 1}
    # ~/ is Option and a slash
    titles = {"\x1bFile\x1bExport…": "@~e", "Zoom": "~/", "Minimize": "@m"}
    assert mac.here(GLOBAL) == {"NSUserKeyEquivalents": titles}
    assert mac.restarted == []
    assert {name for name, result in results.items() if result.sign_out} == {
        f"setting com.apple.symbolichotkeys AppleSymbolicHotKeys {number}" for number in mine
    }
    assert to_do(mac, folder) == []
    # What only this Mac has is saved, and what it had already isn't lost
    save(mac, folder)
    assert data(folder, "com.apple.symbolichotkeys/AppleSymbolicHotKeys.plist") == {
        **mine,
        apples.SCREENSHOT: {"enabled": False},
    }


def test_a_file_goes_with_the_last_thing_in_it(mac: Account, folder: Path) -> None:
    mac.set(KEYS, {"AppleSymbolicHotKeys": new_shortcuts() | {apples.MISSION_CONTROL: {"enabled": False}}})
    mac.set(GLOBAL, {"NSUserKeyEquivalents": {"Zoom": "@z", "Minimize": "@m"}})
    save(mac, folder)
    mac.set(KEYS, {"AppleSymbolicHotKeys": new_shortcuts()})
    mac.set(GLOBAL, {"NSUserKeyEquivalents": {"Zoom": "@z"}})
    save(mac, folder)
    assert [path.name for path in folder.rglob("*.plist")] == ["NSUserKeyEquivalents.plist"]
    assert data(folder, "NSGlobalDomain/NSUserKeyEquivalents.plist") == {"Zoom": "@z"}


# Input sources and modifier keys


def keyboard(name: str, number: int) -> dict[str, Any]:
    return {"InputSourceKind": "Keyboard Layout", "KeyboardLayout ID": number, "KeyboardLayout Name": name}


def test_input_sources_go_to_a_mac_with_some_of_its_own(mac: Account, folder: Path) -> None:
    method = "com.apple.inputmethod.Kotoeri.RomajiTyping"
    kotoeri = {"Bundle ID": method, "InputSourceKind": "Keyboard Input Method"}
    japanese = {"Bundle ID": method, "Input Mode": "com.apple.inputmethod.Japanese", "InputSourceKind": "Input Mode"}
    mac.set(SOURCES, {"AppleEnabledInputSources": [keyboard("German", 3), EMOJI, kotoeri, japanese]})
    group = "setting com.apple.HIToolbox AppleEnabledInputSources"
    assert names(mac) == [f"{group} German", f"{group} {method}", f"{group} com.apple.inputmethod.Japanese"]
    save(mac, folder)
    saved = data(folder, "com.apple.HIToolbox/AppleEnabledInputSources.plist")
    assert saved == {"German": keyboard("German", 3), method: kotoeri, japanese["Input Mode"]: japanese}
    # An older one of the same name is replaced, and what else is there stays
    mac.set(SOURCES, {"AppleEnabledInputSources": [keyboard("U.S.", 0), keyboard("German", 99), EMOJI], "other": 1})
    restore(mac, folder)
    now = mac.here(SOURCES)
    assert now["AppleEnabledInputSources"][:3] == [keyboard("U.S.", 0), keyboard("German", 3), EMOJI]
    assert all(source in now["AppleEnabledInputSources"][3:] for source in (kotoeri, japanese)) and now["other"] == 1
    assert len(now["AppleEnabledInputSources"]) == 5 and to_do(mac, folder) == []
    # Also where macOS has no list yet, or one with something odd in it
    mac.set(SOURCES, {"AppleEnabledInputSources": ["odd"]})
    restore(mac, folder)
    assert len(mac.here(SOURCES)["AppleEnabledInputSources"]) == 4
    mac.set(SOURCES, {})
    restore(mac, folder)
    assert to_do(mac, folder) == [] and len(mac.here(SOURCES)["AppleEnabledInputSources"]) == 3


CAPS_LOCK, COMMAND_KEY, CONTROL_KEY = 30064771129, 30064771299, 30064771300


def pair(key: int, does: int) -> dict[str, int]:
    return {"HIDKeyboardModifierMappingSrc": key, "HIDKeyboardModifierMappingDst": does}


def test_modifier_keys_are_saved_for_each_keyboard(mac: Account, folder: Path) -> None:
    first, second = (f"com.apple.keyboard.modifiermapping.{numbers}" for numbers in ("1133-50475-0", "1452-641-0"))
    domain, group = "currentHost NSGlobalDomain", "setting currentHost NSGlobalDomain"
    here = {
        first: [pair(CAPS_LOCK, CONTROL_KEY), pair(COMMAND_KEY, COMMAND_KEY)],  # the second does what it says
        second: [pair(CAPS_LOCK, COMMAND_KEY)],
        "com.apple.keyboard.other": 1,
    }
    mac.set(GLOBAL, here, this_mac_only=True)
    assert names(mac) == [f"{group} {first} {CAPS_LOCK}", f"{group} {second} {CAPS_LOCK}"]
    save(mac, folder)
    assert data(folder, f"{domain}/{first}.plist") == {str(CAPS_LOCK): pair(CAPS_LOCK, CONTROL_KEY)}
    mac.set(GLOBAL, {first: [pair(COMMAND_KEY, CONTROL_KEY)]}, this_mac_only=True)
    results = restore(mac, folder)
    assert all(result.sign_out and not result.problem for result in results.values()) and len(results) == 2
    now = mac.here(GLOBAL, this_mac_only=True)
    assert now[first] == [pair(COMMAND_KEY, CONTROL_KEY), pair(CAPS_LOCK, CONTROL_KEY)]
    assert now[second] == [pair(CAPS_LOCK, COMMAND_KEY)] and to_do(mac, folder) == []


# Terminal's profiles


def own(name: str, **more: object) -> dict[str, Any]:
    return {"name": name, "type": "Window Settings", "BackgroundColor": apples.color(0.7), **more}


def test_own_profiles_and_a_changed_default_are_saved(mac: Account, folder: Path) -> None:
    home = str(mac.home)
    strange = "Work/life ~ Ünï: *"
    profiles = new_profiles() | {
        strange: own(strange, CommandString=f"{home}/bin/start", keyMapBoundKeys={"F704": "\x1bOP\r\n"}),
        "work/LIFE": own("work/LIFE", BackgroundImageBookmark=b"where it is on this disk"),
    }
    profiles["Clear Dark"]["Bell"] = False
    profiles["Pro"]["columnCount"] = 120
    mac.set(TERMINAL, {"Window Settings": profiles, DEFAULT: "Clear Dark"})
    save(mac, folder)
    # Pro was changed too, but it isn't the default
    prefix = "setting com.apple.Terminal Window Settings"
    assert set(names(mac)) == {
        f"setting com.apple.Terminal {DEFAULT}",
        *(f"{prefix} {name}" for name in (strange, "work/LIFE", "Clear Dark")),
    }
    assert f'"{DEFAULT}" = "Clear Dark"' in (folder / "settings.toml").read_text()
    # One file, whatever the profiles are called
    assert [path.relative_to(folder) for path in folder.rglob("*.plist")] == [
        Path("data/com.apple.Terminal/Window Settings.plist")
    ]
    saved = data(folder, "com.apple.Terminal/Window Settings.plist")
    assert saved[strange]["CommandString"] == "~/bin/start" and saved["work/LIFE"] == own("work/LIFE")

    # On a Mac with a profile of its own, a picture, Apple's older default and another account name
    here = new_profiles() | {"Here": own("Here"), "work/LIFE": own("Old", BackgroundImageBookmark=b"here")}
    mac.set(TERMINAL, {"Window Settings": here, DEFAULT: "Basic", "ProfileCurrentVersion": 2.09})
    results = restore(mac, folder)
    assert len(results) == 4 and not any(result.problem for result in results.values())
    now = mac.here(TERMINAL)
    assert now[DEFAULT] == "Clear Dark" and now["ProfileCurrentVersion"] == 2.09
    assert now["Window Settings"] == here | {
        strange: profiles[strange],
        "Clear Dark": profiles["Clear Dark"],
        "work/LIFE": own("work/LIFE", BackgroundImageBookmark=b"here"),
    }
    assert to_do(mac, folder) == [] and mac.restarted == []


def test_only_the_command_of_a_profile_is_a_path(mac: Account, folder: Path) -> None:
    """A key can type a ~, and a title or a profile's name can start with one."""
    home = str(mac.home)
    keys = {"~006E": "~", "F704": "~/", "F705": f"{home}/bin"}
    mine = own("~/work", CommandString=f"{home}/bin/start", WindowTitle="~", keyMapBoundKeys=keys)
    mac.set(TERMINAL, {"Window Settings": new_profiles() | {"~/work": mine}, DEFAULT: "~/work"})
    save(mac, folder)
    saved = data(folder, "com.apple.Terminal/Window Settings.plist")
    assert saved == {"~/work": mine | {"CommandString": "~/bin/start"}}
    mac.set(TERMINAL, {"Window Settings": new_profiles()})
    restore(mac, folder)
    now = mac.here(TERMINAL)
    assert now["Window Settings"]["~/work"] == mine and now[DEFAULT] == "~/work"
    assert to_do(mac, folder) == []


def test_what_terminal_writes_itself_is_no_change(mac: Account, folder: Path) -> None:
    """It puts its version in each profile, and writes a color in another order."""
    mac.set(TERMINAL, {"Window Settings": {"Mine": own("Mine")}})
    save(mac, folder)
    before = (folder / "data/com.apple.Terminal/Window Settings.plist").read_bytes()
    mine = own("Mine", BackgroundColor=apples.color(0.7, turned=True), ProfileCurrentVersion=2.1)
    mac.set(TERMINAL, {"Window Settings": {"Mine": mine}})
    (comparison,) = compare([MacosSettings(mac)], folder, [], {})
    assert comparison.differences == ()
    mac.set(TERMINAL, {"Window Settings": {"Mine": own("Mine", BackgroundColor=apples.color(0.8))}})
    save(mac, folder)
    assert (folder / "data/com.apple.Terminal/Window Settings.plist").read_bytes() != before
    # What only looks like a property list is a value like any other
    mac.set(TERMINAL, {"Window Settings": {"Mine": own("Mine", Font=b"bplist00 but no more")}})
    save(mac, folder)
    assert to_do(mac, folder) == []


def test_a_picture_is_no_change(mac: Account) -> None:
    profiles = new_profiles()
    profiles["Clear Dark"]["BackgroundImageBookmark"] = b"where it is on this disk"
    mac.set(TERMINAL, {"Window Settings": profiles, DEFAULT: "Clear Dark"})
    assert names(mac) == []


# Finder's views


def test_a_setting_in_a_dictionary_leaves_the_rest_of_it(mac: Account, folder: Path) -> None:
    views = {"DesktopViewSettings": {"GroupBy": "Kind", "IconViewSettings": {"iconSize": 48, "gridOffsetX": 0.0}}}
    mac.set(FINDER, views)
    save(mac, folder)
    text = (folder / "settings.toml").read_text()
    assert '"DesktopViewSettings/GroupBy" = "Kind"  # stacks' in text
    assert '"DesktopViewSettings/IconViewSettings/iconSize" = 48.0  # icon size' in text
    renew(mac)
    restore(mac, folder)
    assert mac.here(FINDER) == views and mac.restarted == ["Finder"] and to_do(mac, folder) == []
    # Also where there is nothing yet, or something that makes no sense
    for here in ({}, {"DesktopViewSettings": "wide"}):
        mac.set(FINDER, here)
        restore(mac, folder)
        assert mac.here(FINDER) == {"DesktopViewSettings": {"GroupBy": "Kind", "IconViewSettings": {"iconSize": 48.0}}}


@pytest.mark.parametrize(
    ("groups", "order", "chosen"),
    [("None", "name", ["order"]), ("Kind", "name", ["groups"]), ("Kind", "size", ["groups", "order"])],
)
def test_an_order_that_finder_sets_with_the_groups_isnt_saved(
    groups: str, order: str, chosen: list[str], mac: Account
) -> None:
    mac.set(FINDER, {"DesktopViewSettings": {"GroupBy": groups, "IconViewSettings": {"arrangeBy": order}}})
    called = {"groups": "GroupBy", "order": "IconViewSettings/arrangeBy"}
    assert names(mac) == [f"setting com.apple.finder DesktopViewSettings/{called[each]}" for each in chosen]


# What kitroll can't tell


@pytest.mark.parametrize("problem", ["gone", "empty", "another format", "no property list"])
@pytest.mark.parametrize(
    ("place", "domain", "setting"),
    [
        ("DOCK", DOCK, "persistent-apps"),
        ("KEYBOARD", KEYS, "AppleSymbolicHotKeys"),
        ("TERMINAL", TERMINAL, "Window Settings"),
    ],
)
def test_without_apples_files_nothing_is_saved(
    place: str, domain: str, setting: str, problem: str, mac: Account, folder: Path
) -> None:
    mac.set(DOCK, {"persistent-apps": new_dock()[:2]})
    mac.set(KEYS, {"AppleSymbolicHotKeys": {apples.MISSION_CONTROL: {"enabled": False}}})
    mac.set(TERMINAL, {"Window Settings": {"Mine": own("Mine")}})
    save(mac, folder)
    before = {path: path.read_bytes() for path in folder.rglob("*") if path.is_file()}
    for path in list(getattr(nested, place).rglob("*.*")):
        if path.is_file():
            content = {"empty": b"", "no property list": b"<plist><dict>"}.get(problem)
            path.unlink() if problem == "gone" else path.write_bytes(content or b"<plist><array/></plist>")
    waiting = save(mac, folder)
    assert waiting and all(name.startswith(f"setting {domain} {setting}") for name in waiting)
    assert {path: path.read_bytes() for path in before} == before
    found = gaps(compare([MacosSettings(mac)], folder, [], {}), [])
    assert all("Update kitroll" in why for why in {**found, **waiting}.values())


@pytest.mark.parametrize(
    ("domain", "name", "value"),
    [
        (KEYS, "AppleSymbolicHotKeys", ["x"]),
        (KEYS, "AppleSymbolicHotKeys", {"32": {"enabled": True, "value": 5}}),
        (GLOBAL, "NSUserKeyEquivalents", {"Zoom": 5}),
        (GLOBAL, "NSUserKeyEquivalents", "Zoom"),
        (TERMINAL, "Window Settings", {"Mine": "x"}),
        (DOCK, "persistent-apps", "x"),
        (DOCK, "persistent-others", [{"tile-type": "url-tile", "tile-data": {}}]),
        (SOURCES, "AppleEnabledInputSources", ["x"]),
        (SOURCES, "AppleEnabledInputSources", [{"InputSourceKind": "Keyboard Layout"}]),
        (GLOBAL, "AppleLanguages", [1]),
    ],
)
def test_a_value_that_makes_no_sense_is_named(domain: str, name: str, value: object, mac: Account) -> None:
    mac.set(domain, {name: value})
    part = MacosSettings(mac)
    assert part.read() == [] and part.gaps().keys() == {f"setting {domain} {name}"}


# data/ from elsewhere


def test_a_file_that_this_version_doesnt_know(mac: Account, folder: Path) -> None:
    path = folder / "data/com.apple.made-up/Some things.plist"
    path.parent.mkdir(parents=True)
    path.write_bytes(defaults.to_xml({"One": {"a": 1}}))
    name = "setting com.apple.made-up Some things One"
    assert {item.name: item.step for item in to_do(mac, folder)} == {name: NOT_KNOWN}
    # A Mac that never got it leaves it there. On one that has nothing to wait for, it goes
    mac.set(GLOBAL, {"NSUserKeyEquivalents": {"Zoom": "@z"}})
    assert save(mac, folder, {name: ""}) == {name: ""}
    assert defaults.from_xml(path.read_bytes()) == {"One": {"a": 1}}
    save(mac, folder)
    assert not path.exists()


def test_a_file_that_was_changed_by_hand_is_an_error(
    mac: Account, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = folder / "data/com.apple.Terminal/Window Settings.plist"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"secret")

    def refuse(*_: object) -> bytes:
        raise KitrollError("plutil failed", unlogged=":\nsecret")

    monkeypatch.setattr(preferences, "_converted", refuse)
    with pytest.raises(KitrollError, match=r"Window Settings.plist isn't a property list") as raised:
        MacosSettings(mac).load(folder)
    assert "secret" not in str(raised.value) and raised.value.unlogged == ":\nsecret"
    monkeypatch.setattr(preferences, "_converted", lambda *_: b"<plist><array/></plist>")
    with pytest.raises(KitrollError, match=r"Window Settings.plist must have a dictionary in it"):
        MacosSettings(mac).load(folder)


@pytest.mark.parametrize(
    "line",
    ['"Window Settings" = "secret"', '"Window Settings" = 5', '"Window Settings" = {secret = 1}'],
)
def test_what_belongs_in_data_isnt_in_settings_toml(line: str, mac: Account, folder: Path) -> None:
    (folder / "settings.toml").write_text(f'["com.apple.Terminal"]\n{line}\n')
    with pytest.raises(KitrollError, match=r"has a value of another type") as raised:
        MacosSettings(mac).load(folder)
    assert "secret" not in str(raised.value)


@pytest.mark.parametrize("line", ['persistent-apps = "secret"', "persistent-apps = [5]"])
def test_a_dock_that_isnt_a_list_of_text_is_an_error(line: str, mac: Account, folder: Path) -> None:
    (folder / "settings.toml").write_text(f'["com.apple.dock"]\n{line}\n')
    with pytest.raises(KitrollError, match=r"persistent-apps in .* has a value of another type"):
        MacosSettings(mac).load(folder)


def test_a_value_is_in_no_repr(mac: Account) -> None:
    """So that it can't get in a log."""
    mac.set(TERMINAL, {"Window Settings": {"Mine": own("Mine", CommandString="made-up-5ecret")}})
    (item,) = MacosSettings(mac).read()
    assert "5ecret" not in repr(item) and "5ecret" not in repr(item.value) and item.shown == ""
