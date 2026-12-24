"""kitroll save puts what somebody chose in the settings that hold several things in the settings repo: the Dock's apps,
keyboard shortcuts, how Finder shows files, and Terminal's profiles. kitroll apply adds that to what the Mac has, and
leaves the rest.

This changes settings with defaults, as anybody can, and puts them all back. That an untouched Mac has none of them to
save is in the scenario macos-settings."""

import contextlib
import plistlib
import shutil
import subprocess
import time
import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from machines import MAC, Results, World

from scenarios.macos_settings import ids, read, restarted

DOCK, KEYS, GLOBAL, FINDER, TERMINAL = (
    "com.apple.dock",
    "com.apple.symbolichotkeys",
    "NSGlobalDomain",
    "com.apple.finder",
    "com.apple.Terminal",
)
CHANGED = (
    (DOCK, "persistent-apps"),
    (KEYS, "AppleSymbolicHotKeys"),
    (GLOBAL, "NSUserKeyEquivalents"),
    (FINDER, "DesktopViewSettings"),
    (FINDER, "StandardViewSettings"),
    (TERMINAL, "Window Settings"),
    (TERMINAL, "Default Window Settings"),
)
APPLES_PROFILES = Path("/System/Applications/Utilities/Terminal.app/Contents/Resources/Initial Settings")
APP = Path.home() / "Applications/Kitroll Made Up.app"  # one that isn't installed on the second Mac
SPACE, TEXTEDIT = "small-spacer-tile", "/System/Applications/TextEdit.app"
MISSION_CONTROL, SCREENSHOT, SPACE_2 = "32", "28", "119"
SECONDS = 30  # how long an app may take to open or close

# What somebody chose on the first Mac
SHORTCUTS = {
    MISSION_CONTROL: {"enabled": False},
    SPACE_2: {"enabled": True, "value": {"type": "standard", "parameters": [65535, 19, 262144]}},
}
TITLES = {"Zoom": "~/", "\x1bFile\x1bMade Up Title…": "@~^k"}
DESKTOP = {"iconSize": 48.0, "showItemInfo": True}
LIST = {"textSize": 15.0, "calculateAllSizes": True}
PROFILE, COMMAND = "Kitroll / Made ~ Up é", "bin/kitroll-made-up --start"
# What the second Mac has of its own
OWN_SHORTCUT = {SCREENSHOT: {"enabled": False}}
OWN_TITLE = {"Minimize": "@~^m"}
OWN_PROFILE = "Kitroll Own"


def run(world: World, results: Results) -> None:
    world.values |= {COMMAND, APP.stem}
    before = {(domain, name): read(domain).get(name) for domain, name in CHANGED}
    was_open = bool(ids("Terminal"))
    try:
        check(world, results, before)
    finally:
        quit_terminal()
        for (domain, name), value in before.items():
            if value is None:
                subprocess.run(["defaults", "delete", domain, name], capture_output=True)
            else:
                put(domain, {name: value})
        subprocess.run(["killall", "Dock", "Finder"], capture_output=True)
        shutil.rmtree(APP, ignore_errors=True)
        if was_open:
            subprocess.run(["open", "-a", "Terminal"])


def check(world: World, results: Results, before: dict[tuple[str, str], Any]) -> None:
    world.kitroll("init", world.url, "--name", MAC, "--yes")
    tiles, profiles = before[DOCK, "persistent-apps"], before[TERMINAL, "Window Settings"]

    # The first Mac: somebody took out the third app, and added a space and two apps
    APP.mkdir(parents=True)
    chosen = [*tiles[:2], {"tile-type": SPACE, "tile-data": {}}, *tiles[3:], tile(TEXTEDIT), tile(str(APP))]
    in_dock = names(chosen)
    set_dock(chosen)
    put(KEYS, {"AppleSymbolicHotKeys": before[KEYS, "AppleSymbolicHotKeys"] | SHORTCUTS})
    put(GLOBAL, {"NSUserKeyEquivalents": TITLES})
    desktop = before[FINDER, "DesktopViewSettings"]
    desktop = desktop | {"GroupBy": "Kind", "IconViewSettings": desktop["IconViewSettings"] | DESKTOP}
    folders = before[FINDER, "StandardViewSettings"]
    folders = folders | {"ExtendedListViewSettingsV2": folders["ExtendedListViewSettingsV2"] | LIST}
    put(FINDER, {"DesktopViewSettings": desktop, "StandardViewSettings": folders})
    mine = plistlib.loads((APPLES_PROFILES / "Pro.terminal").read_bytes()) | {
        "name": PROFILE,
        "CommandString": f"{Path.home()}/{COMMAND}",
        # A key that types ~, or the start of a path, isn't the home folder
        "keyMapBoundKeys": {"F704": "\x1bOP", "$F705": "\x01\r\n\x7f", "~006E": "~", "F706": "~/"},
        "BackgroundImageBookmark": b"where a picture is on this disk",
    }
    dark = profiles["Clear Dark"] | {"columnCount": 101}
    put(TERMINAL, {"Window Settings": profiles | {PROFILE: mine, "Clear Dark": dark}})
    world.kitroll("save", "--yes")

    saved = tomllib.loads(world.saved("settings.toml"))
    there = [Path(app).stem for app in saved.get(DOCK, {}).get("persistent-apps", [])]
    results.check("a save has the Dock's apps in their order", there == in_dock, str(there))
    wanted: dict[str, object] = {"DesktopViewSettings/GroupBy": "Kind"}
    wanted |= {f"DesktopViewSettings/IconViewSettings/{name}": value for name, value in DESKTOP.items()}
    wanted |= {f"StandardViewSettings/ExtendedListViewSettingsV2/{name}": value for name, value in LIST.items()}
    results.check("a save has Finder's views", saved.get(FINDER) == wanted, str(saved.get(FINDER)))
    results.check("a save has the shortcuts", data(world, KEYS, "AppleSymbolicHotKeys") == SHORTCUTS)
    results.check("a save has the ones for menu items", data(world, GLOBAL, "NSUserKeyEquivalents") == TITLES)
    found = data(world, TERMINAL, "Window Settings")
    results.check("a save has the own profile and the changed default", found.keys() == {PROFILE, "Clear Dark"})
    own = found.get(PROFILE, {})
    right = own.get("CommandString") == f"~/{COMMAND}" and own.get("keyMapBoundKeys") == mine["keyMapBoundKeys"]
    results.check("a profile has its keys, and ~ for the home folder in its command", right)
    results.check("a profile has no place on this disk", "BackgroundImageBookmark" not in own)

    # The second Mac: as it was, with a few things of its own, without the app, and with Terminal open
    shutil.rmtree(APP)
    set_dock(tiles)
    put(KEYS, {"AppleSymbolicHotKeys": before[KEYS, "AppleSymbolicHotKeys"] | OWN_SHORTCUT})
    put(GLOBAL, {"NSUserKeyEquivalents": OWN_TITLE})
    put(FINDER, {name: before[FINDER, name] for name in ("DesktopViewSettings", "StandardViewSettings")})
    theirs = mine | {"name": OWN_PROFILE}
    put(TERMINAL, {"Window Settings": profiles | {OWN_PROFILE: theirs}, "Default Window Settings": "Basic"})
    subprocess.run(["open", "-a", "Terminal"], check=True)
    results.check("Terminal is open", until(lambda: bool(ids("Terminal"))))
    terminal, dock = ids("Terminal"), ids("Dock")
    world.kitroll("apply", "--yes", fails=True)  # for the app that isn't there
    results.check("the Dock was restarted", restarted("Dock", dock))
    now = settled_dock()
    results.check("the Dock has the apps that are there", now == [app for app in in_dock if app != APP.stem], str(now))
    waiting = [item["name"] for item in world.status()["waiting"]]
    results.check("the Dock's apps wait", waiting == [f"setting {DOCK} persistent-apps"], str(waiting))

    start = before[KEYS, "AppleSymbolicHotKeys"]
    results.check("the shortcuts are there", read(KEYS)["AppleSymbolicHotKeys"] == start | OWN_SHORTCUT | SHORTCUTS)
    results.check("so are the ones for menu items", read(GLOBAL)["NSUserKeyEquivalents"] == OWN_TITLE | TITLES)
    # But for the order: Finder sets one when it starts, if there are groups
    finder, icons = read(FINDER), "IconViewSettings"
    now_there = finder["DesktopViewSettings"]
    now_there = now_there | {icons: now_there[icons] | {"arrangeBy": desktop[icons]["arrangeBy"]}}
    results.check("the desktop has its view, and the rest of its own", now_there == desktop, str(now_there))
    listed = finder["StandardViewSettings"]["ExtendedListViewSettingsV2"]
    results.check("so do the folders", listed == folders["ExtendedListViewSettingsV2"], str(listed))
    others = before[FINDER, "StandardViewSettings"].keys() - finder["StandardViewSettings"].keys()
    results.check("Finder's other views are still there", not others, str(others))
    there_now = read(TERMINAL)
    del mine["BackgroundImageBookmark"]
    has = there_now["Window Settings"]
    right = has.get(PROFILE) == mine and has["Clear Dark"] == dark
    results.check("Terminal has the profile and the changed one", right)
    lost = {*profiles, OWN_PROFILE} - has.keys()
    results.check("Terminal's other profiles are still there", not lost, str(lost))
    results.check("the changed one is the default", there_now["Default Window Settings"] == "Clear Dark")
    results.check("Terminal wasn't restarted", ids("Terminal") == terminal, f"{terminal}, now {ids('Terminal')}")

    # Terminal had its old profiles in memory. Closed and opened again, it takes the new ones
    results.check("Terminal closes", quit_terminal())
    subprocess.run(["open", "-a", "Terminal"], check=True)
    taken = until(lambda: "ProfileCurrentVersion" in read(TERMINAL)["Window Settings"].get(PROFILE, {}))
    results.check("Terminal opens with the new profiles, and keeps them", taken)

    # Once the app is there, it goes in its place, and then nothing is left to do
    APP.mkdir()
    dock = ids("Dock")
    world.kitroll("apply", "--yes")
    results.check("the Dock was restarted for the last app", restarted("Dock", dock))
    now = settled_dock()
    results.check("the Dock has all apps in their order", now == in_dock, str(now))
    world.kitroll("save", "--yes")  # what this Mac has of its own
    commits, dock = world.commits(), ids("Dock")
    world.kitroll("save", "--yes")
    world.kitroll("apply", "--yes")
    status = world.status()
    nothing = not status["to_save"] and not status["waiting"] and world.commits() == commits and ids("Dock") == dock
    results.check("a second save and apply find nothing to do", nothing, str(status))
    found = data(world, TERMINAL, "Window Settings")
    results.check("the last save added this Mac's own profile", found.keys() == {PROFILE, "Clear Dark", OWN_PROFILE})
    views = tomllib.loads(world.saved("settings.toml")).get(FINDER)
    results.check("and nothing that Finder changed by itself", views == wanted, str(views))


def data(world: World, domain: str, setting: str) -> dict[str, Any]:
    """What the settings repo has of a setting."""
    text = world.saved(f"data/{domain}/{setting}.plist")
    if not text:
        return {}
    return from_xml(text.encode())


def from_xml(xml: bytes) -> dict[str, Any]:
    command = ["plutil", "-convert", "binary1", "-o", "-", "-"]
    found: dict[str, Any] = plistlib.loads(subprocess.run(command, input=xml, capture_output=True, check=True).stdout)
    return found


def put(domain: str, settings: dict[str, Any]) -> None:
    content = plistlib.dumps(settings, fmt=plistlib.FMT_BINARY)
    subprocess.run(["defaults", "import", domain, "-"], input=content, check=True)


def tile(app: str) -> dict[str, Any]:
    return {"tile-type": "file-tile", "tile-data": {"file-data": {"_CFURLString": app, "_CFURLStringType": 0}}}


def names(tiles: list[dict[str, Any]]) -> list[str]:
    """What is in the Dock: the names of the apps, and what the Dock calls its spaces."""
    places = [tile["tile-data"].get("file-data", {}).get("_CFURLString", tile["tile-type"]) for tile in tiles]
    return [Path(unquote(place)).stem for place in places]


def set_dock(tiles: list[dict[str, Any]]) -> None:
    before = ids("Dock")
    put(DOCK, {"persistent-apps": tiles})
    subprocess.run(["killall", "Dock"], check=True)
    restarted("Dock", before)
    settled_dock()


def settled_dock() -> list[str]:
    """What is in the Dock, once it has read its settings and written them again: then every app has a URL."""

    def is_settled() -> bool:
        apps = [tile["tile-data"].get("file-data") for tile in read(DOCK)["persistent-apps"]]
        return all(app["_CFURLStringType"] == 15 for app in apps if app)

    until(is_settled)
    return names(read(DOCK)["persistent-apps"])


def quit_terminal() -> bool:
    ask = ["osascript", "-e", 'tell application "Terminal" to quit']
    with contextlib.suppress(subprocess.TimeoutExpired):
        subprocess.run(ask, capture_output=True, timeout=SECONDS)
    return until(lambda: not ids("Terminal"))


def until(is_so: Callable[[], bool]) -> bool:
    """Wait until something is so, and say whether it came to that."""
    end = time.monotonic() + SECONDS
    while not is_so():
        if time.monotonic() > end:
            return False
        time.sleep(0.5)
    return True
