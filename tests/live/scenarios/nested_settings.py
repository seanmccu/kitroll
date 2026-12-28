"""kitroll save puts what somebody chose in the settings that hold several things in the settings repo: the Dock's apps
and folders, keyboard shortcuts, input sources, modifier keys, languages and formats, how Finder shows files, and
Terminal's profiles. kitroll apply adds that to what the Mac has, and leaves the rest.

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

from scenarios.macos_settings import bare, defaults, ids, read, restarted

DOCK, KEYS, GLOBAL, FINDER, TERMINAL, SOURCES, ONE_MAC, SPOTLIGHT = (
    "com.apple.dock",
    "com.apple.symbolichotkeys",
    "NSGlobalDomain",
    "com.apple.finder",
    "com.apple.Terminal",
    "com.apple.HIToolbox",
    "currentHost NSGlobalDomain",
    "com.apple.Spotlight",
)
KEYBOARD, OTHER_KEYBOARD = (f"com.apple.keyboard.modifiermapping.{which}" for which in ("1452-641-0", "1133-50475-0"))
CHANGED = (
    (DOCK, "persistent-apps"),
    (DOCK, "persistent-others"),
    (KEYS, "AppleSymbolicHotKeys"),
    (GLOBAL, "NSUserKeyEquivalents"),
    (FINDER, "DesktopViewSettings"),
    (FINDER, "StandardViewSettings"),
    (TERMINAL, "Window Settings"),
    (TERMINAL, "Default Window Settings"),
    (SOURCES, "AppleEnabledInputSources"),
    (ONE_MAC, KEYBOARD),
    (ONE_MAC, OTHER_KEYBOARD),
    (GLOBAL, "AppleLanguages"),
    (GLOBAL, "NSUserQuotesArray"),
    (GLOBAL, "AppleFirstWeekday"),
    (SPOTLIGHT, "DisabledUTTypes"),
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
FOLDER = Path.home() / "Kitroll Made Up Folder"
DISK = "/"  # the startup disk
GERMAN = {"InputSourceKind": "Keyboard Layout", "KeyboardLayout ID": 3, "KeyboardLayout Name": "German"}
CAPS_LOCK, CONTROL, COMMAND_KEY = 30064771129, 30064771300, 30064771299
CAPS_AS_CONTROL = {"HIDKeyboardModifierMappingSrc": CAPS_LOCK, "HIDKeyboardModifierMappingDst": CONTROL}
LISTS = {
    (GLOBAL, "AppleLanguages"): ["en-US", "de-DE"],
    (GLOBAL, "NSUserQuotesArray"): ["«", "»", "‹", "›"],
    (SPOTLIGHT, "DisabledUTTypes"): ["public.movie"],
}
# What the second Mac has of its own
OWN_SHORTCUT = {SCREENSHOT: {"enabled": False}}
OWN_TITLE = {"Minimize": "@~^m"}
OWN_PROFILE = "Kitroll Own"
FRENCH = {"InputSourceKind": "Keyboard Layout", "KeyboardLayout ID": 1, "KeyboardLayout Name": "French"}
OWN_KEY = {"HIDKeyboardModifierMappingSrc": COMMAND_KEY, "HIDKeyboardModifierMappingDst": CONTROL}


def run(world: World, results: Results) -> None:
    world.values |= {COMMAND, APP.stem, FOLDER.name}
    make_terminals_profiles()
    before = {(domain, name): read(domain).get(name) for domain, name in CHANGED}
    was_open = bool(ids("Terminal"))
    try:
        check(world, results, before)
    finally:
        quit_terminal()
        for (domain, name), value in before.items():
            if value is None:
                subprocess.run([*defaults(domain), "delete", bare(domain), name], capture_output=True)
            else:
                put(domain, {name: value})
        subprocess.run(["killall", "Dock", "Finder"], capture_output=True)
        shutil.rmtree(APP, ignore_errors=True)
        shutil.rmtree(FOLDER, ignore_errors=True)
        if was_open:
            subprocess.run(["open", "-a", "Terminal"])


def make_terminals_profiles() -> None:
    """Terminal writes its profiles when it is opened for the first time, which nobody has done on GitHub's Macs. When
    it is opened for the second time, it changes them once more, and says so in the last of these."""

    def has(name: str) -> Callable[[], bool]:
        return lambda: name in read(TERMINAL)

    for is_written in (has("Window Settings"), has("DefaultProfilesVersion")):
        if not is_written():
            subprocess.run(["open", "-a", "Terminal"], check=True)
            until(is_written)
            quit_terminal()


def check(world: World, results: Results, before: dict[tuple[str, str], Any]) -> None:
    world.kitroll("add", world.url, "--name", MAC, "--no-confirm")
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
    sources, stack = before[SOURCES, "AppleEnabledInputSources"], before[DOCK, "persistent-others"]
    FOLDER.mkdir()
    set_right([*stack, *({**tile(place), "tile-type": "directory-tile"} for place in (str(FOLDER), DISK))])
    put(SOURCES, {"AppleEnabledInputSources": [*sources, GERMAN]})
    put(ONE_MAC, {KEYBOARD: [CAPS_AS_CONTROL]})
    put(GLOBAL, {"AppleFirstWeekday": {"gregorian": 2}})
    for (domain, name), texts in LISTS.items():
        put(domain, {name: texts})
    world.kitroll("save", "--no-confirm")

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

    in_right = saved.get(DOCK, {}).get("persistent-others")
    there_too = [*(place.replace(str(Path.home()), "~", 1) for place in places(stack)), f"~/{FOLDER.name}", DISK]
    results.check("a save has the folders on the Dock's right side", in_right == there_too, str(in_right))
    keyboards = data(world, SOURCES, "AppleEnabledInputSources")
    results.check("a save has the input sources", keyboards.get("German") == GERMAN, str(keyboards.keys()))
    no_keyboard = [name for name, source in keyboards.items() if source["InputSourceKind"].startswith("Non Keyboard")]
    results.check("a save has none that macOS added", not no_keyboard, str(no_keyboard))
    results.check("a save has the modifier keys", data(world, ONE_MAC, KEYBOARD) == {str(CAPS_LOCK): CAPS_AS_CONTROL})
    lists = {(domain, name): saved.get(domain, {}).get(name) for domain, name in LISTS}
    results.check("a save has the lists of texts", lists == LISTS, str(lists))
    first_day = saved.get(GLOBAL, {}).get("AppleFirstWeekday/gregorian")
    results.check("a save has the first day of the week", first_day == 2, str(first_day))

    # The second Mac: as it was, with a few things of its own, without the app, and with Terminal open
    shutil.rmtree(APP)
    set_dock(tiles)
    put(KEYS, {"AppleSymbolicHotKeys": before[KEYS, "AppleSymbolicHotKeys"] | OWN_SHORTCUT})
    put(GLOBAL, {"NSUserKeyEquivalents": OWN_TITLE})
    put(FINDER, {name: before[FINDER, name] for name in ("DesktopViewSettings", "StandardViewSettings")})
    theirs = mine | {"name": OWN_PROFILE}
    put(TERMINAL, {"Window Settings": profiles | {OWN_PROFILE: theirs}, "Default Window Settings": "Basic"})
    set_right(stack)
    put(SOURCES, {"AppleEnabledInputSources": [*sources, FRENCH]})
    put(ONE_MAC, {KEYBOARD: [OWN_KEY], OTHER_KEYBOARD: [OWN_KEY]})
    put(GLOBAL, {"AppleFirstWeekday": {"japanese": 3}})
    for domain, name in LISTS:
        put(domain, {name: before[domain, name] or []})
    subprocess.run(["open", "-a", "Terminal"], check=True)
    results.check("Terminal is open", until(lambda: bool(ids("Terminal"))))
    terminal, dock = ids("Terminal"), ids("Dock")
    world.kitroll("apply", "--no-confirm", fails=True)  # for the app that isn't there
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
    now = places(settled_right())
    results.check("the Dock has the folders, and the old ones", now == [*places(stack), str(FOLDER), DISK], str(now))
    now_on = read(SOURCES)["AppleEnabledInputSources"]
    results.check("the input sources are added", now_on == [*sources, FRENCH, GERMAN], str(now_on))
    keys = {name: read(ONE_MAC).get(name) for name in (KEYBOARD, OTHER_KEYBOARD)}
    added = keys == {KEYBOARD: [OWN_KEY, CAPS_AS_CONTROL], OTHER_KEYBOARD: [OWN_KEY]}
    results.check("so are the modifier keys", added, str(keys))
    lists = {(domain, name): read(domain).get(name) for domain, name in LISTS}
    results.check("the lists of texts are there", lists == LISTS, str(lists))
    days = read(GLOBAL)["AppleFirstWeekday"]
    results.check("so is the first day of the week", days == {"japanese": 3, "gregorian": 2}, str(days))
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
    world.kitroll("apply", "--no-confirm")
    results.check("the Dock was restarted for the last app", restarted("Dock", dock))
    now = settled_dock()
    results.check("the Dock has all apps in their order", now == in_dock, str(now))
    world.kitroll("save", "--no-confirm")  # what this Mac has of its own
    commits, dock = world.commits(), ids("Dock")
    world.kitroll("save", "--no-confirm")
    world.kitroll("apply", "--no-confirm")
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
    subprocess.run([*defaults(domain), "import", bare(domain), "-"], input=content, check=True)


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


def places(tiles: list[dict[str, Any]]) -> list[str]:
    """Where the folders on the Dock's right side are."""
    urls = [tile["tile-data"]["file-data"]["_CFURLString"] for tile in tiles]
    return [unquote(url.removeprefix("file://")).rstrip("/") or "/" for url in urls]


def set_right(tiles: list[dict[str, Any]]) -> None:
    before = ids("Dock")
    put(DOCK, {"persistent-others": tiles})
    subprocess.run(["killall", "Dock"], check=True)
    restarted("Dock", before)
    settled_right()


def settled_right() -> list[dict[str, Any]]:
    """The folders on the Dock's right side, once it has written them again."""

    def is_settled() -> bool:
        return all(tile["tile-data"]["file-data"]["_CFURLStringType"] == 15 for tile in read(DOCK)["persistent-others"])

    until(is_settled)
    found: list[dict[str, Any]] = read(DOCK)["persistent-others"]
    return found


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
