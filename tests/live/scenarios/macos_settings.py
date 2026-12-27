"""kitroll save puts the macOS settings that were changed in the settings repo, and nothing that macOS set by itself.
kitroll apply sets them again with the types they had, and restarts only the processes that need it.
A domain that defaults can't export stops none of the others.

This changes settings with defaults, as anybody can, and puts them all back. The two rounds need different processes, so
in each one the others have to stay as they are."""

import json
import plistlib
import subprocess
import time
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from machines import MAC, Results, World

RESTART_SECONDS = 30  # how long macOS may take to start a process again
ONE_MAC = "currentHost "
SHOTS = "Kitroll Made Up Screenshots"
SOUND = "Library/Sounds/Kitroll Made Up.aiff"
FAILS, MADE_UP = "com.apple.screencapture", "KitrollMadeUp"  # a domain that defaults can't export then
# What the image of CI's VM sets on purpose: full keyboard navigation for its own setup, and no screen saver
IMAGE = {("NSGlobalDomain", "AppleKeyboardUIMode"), ("currentHost com.apple.screensaver", "idleTime")}
# What is chosen while a Mac is set up. It is always saved
SETUP = {("NSGlobalDomain", "AppleLocale"), ("NSGlobalDomain", "AppleLanguages")}
SETUP_DATA = f"machines/{MAC}/data/com.apple.HIToolbox/AppleEnabledInputSources.plist"


@dataclass(frozen=True)
class Round:
    """Settings that are changed together, by their domain as kitroll calls it."""

    wanted: dict[str, dict[str, object]]
    restarts: set[str]


ROUNDS = (
    Round(
        {
            "com.apple.dock": {
                "autohide": True,
                "largesize": 71.5,
                "orientation": "left",
                "enterMissionControlByTopWindowDrag": False,
                "wvous-tl-modifier": 131072,
            },
            "com.apple.screencapture": {"location": str(Path.home() / SHOTS), "target": "clipboard"},
            "NSGlobalDomain": {
                "KeyRepeat": 12,
                "com.apple.mouse.linear": True,
                "SLSMenuBarUseBlurredAppearance": True,
                "com.apple.sound.beep.sound": str(Path.home() / SOUND),
                "com.apple.sound.uiaudio.enabled": 0,
                "AppleTemperatureUnit": "Celsius",
                "TISRomanSwitchState": 1,
            },
            "com.apple.sharingd": {"DiscoverableMode": "Off"},
            "currentHost com.apple.coreservices.useractivityd": {"ActivityAdvertisingAllowed": False},
            "currentHost com.apple.screensaver": {"idleTime": 540},
            # Tap to click and no zoom, in the three places where System Settings writes a gesture
            "com.apple.AppleMultitouchTrackpad": {"Clicking": 1, "TrackpadPinch": 0},
            "com.apple.driver.AppleBluetoothMultitouch.trackpad": {"Clicking": 1, "TrackpadPinch": 0},
            "currentHost NSGlobalDomain": {"com.apple.mouse.tapBehavior": 1, "com.apple.trackpad.pinchGesture": False},
            "com.apple.AppleMultitouchMouse": {"MouseButtonMode": "TwoButton"},
            "com.apple.driver.AppleBluetoothMultitouch.mouse": {"MouseButtonMode": "TwoButton"},
        },
        {"Dock", "SystemUIServer"},
    ),
    Round(
        {
            "com.apple.finder": {
                "ShowPathbar": True,
                "FXPreferredViewStyle": "clmv",
                "FXArrangeGroupViewBy": "Kind",
                "WarnOpeningItemsLimit": 40,
            },
            "com.apple.menuextra.clock": {"ShowDate": 2, "ShowAMPM": False},
            "currentHost com.apple.controlcenter": {"AirplayReceiverEnabled": False},
            "com.apple.WindowManager": {"EnableTiledWindowMargins": False, "HideDesktop": False},
            "com.apple.Terminal": {"NewTabSettingsBehavior": 1, "FocusFollowsMouse": True},
            # CI's Mac lets this test write it. Another Mac needs Full Disk Access for that
            "com.apple.universalaccess": {"reduceMotion": True, "hoverTextFontSize": 40.0, "slowKeyDelay": 500},
        },
        {"Finder", "ControlCenter", "WindowManager"},
    ),
)
PROCESSES = {process for round_ in ROUNDS for process in round_.restarts}


def run(world: World, results: Results) -> None:
    world.values |= {SHOTS, SOUND}
    before = {domain: read(domain) for round_ in ROUNDS for domain in round_.wanted}
    world.kitroll("add-mac", world.url, "--name", MAC, "--no-confirm")
    saved = tomllib.loads(world.saved("settings.toml") or "")
    by_itself = {(domain, name) for domain, settings in saved.items() for name in settings}
    results.check("a save has what was chosen while the Mac was set up", by_itself >= SETUP, str(sorted(by_itself)))
    by_itself -= IMAGE | SETUP
    # If this fails after an update, macOS sets one more by itself: that is another default for the list, or it goes off
    results.check("a save has nothing that macOS set by itself", not by_itself, str(sorted(by_itself)))
    data = world.git("ls-tree", "-r", "--name-only", "main", f"machines/{MAC}/data/").decode()
    # The keyboard is chosen in the setup too
    results.check("a save has no shortcut or Terminal profile that macOS made", data.split() == [SETUP_DATA], data)
    try:
        for round_ in ROUNDS:
            for domain, settings in round_.wanted.items():
                change(domain, settings)
        world.kitroll("save", "--no-confirm")
        saved = tomllib.loads(world.saved("settings.toml") or "")
        wanted = {domain: dict(settings) for round_ in ROUNDS for domain, settings in round_.wanted.items()}
        wanted["com.apple.screencapture"]["location"] = f"~/{SHOTS}"  # for an account with another name
        wanted["NSGlobalDomain"]["com.apple.sound.beep.sound"] = f"~/{SOUND}"
        there = {domain: {name: saved.get(domain, {}).get(name) for name in wanted[domain]} for domain in wanted}
        results.check("a save puts what was changed in settings.toml", same(there, wanted), str(there))
        for number, round_ in enumerate(ROUNDS, 1):
            check(world, results, round_, f"round {number}: ")
        one_that_fails(world, results)
    finally:
        for round_ in ROUNDS:
            for domain, settings in round_.wanted.items():
                change(domain, {name: before[domain].get(name) for name in settings})
        subprocess.run(["killall", *PROCESSES], capture_output=True)


def check(world: World, results: Results, round_: Round, which: str) -> None:
    for domain, settings in round_.wanted.items():
        change(domain, dict.fromkeys(settings))
    names = {f"setting {domain} {name}" for domain, settings in round_.wanted.items() for name in settings}
    status = world.status()
    gone = {change["name"] for change in status["to_save"]}
    results.check(f"{which}status sees what was changed back", gone == names, str(gone))
    results.check(f"{which}status --json has no value", SHOTS not in json.dumps(status))

    others = {domain: untouched(domain, settings) for domain, settings in round_.wanted.items()}
    running = {process: ids(process) for process in PROCESSES}
    results.check(f"{which}every process was running", all(running.values()), str(running))
    world.kitroll("apply", "--no-confirm")
    now = {domain: {name: read(domain).get(name) for name in settings} for domain, settings in round_.wanted.items()}
    results.check(f"{which}an apply sets all of them, with their types", same(now, round_.wanted), str(now))
    lost = [name for domain, kept in others.items() for name in kept if name not in read(domain)]
    results.check(f"{which}an apply leaves the other settings there", not lost, ", ".join(lost))
    for process in sorted(round_.restarts):
        again = restarted(process, running[process])
        results.check(f"{which}{process} was restarted", again, f"{running[process]}, now {ids(process)}")
    alone = {process for process in PROCESSES - round_.restarts if ids(process) != running[process]}
    results.check(f"{which}no other process was restarted", not alone, ", ".join(sorted(alone)))
    commits, running = world.commits(), {process: ids(process) for process in PROCESSES}
    world.kitroll("save", "--no-confirm")
    world.kitroll("apply", "--no-confirm")
    status = world.status()
    nothing = not status["to_save"] and not status["waiting"] and world.commits() == commits
    nothing = nothing and running == {process: ids(process) for process in PROCESSES}
    results.check(f"{which}a second save and apply find nothing to do", nothing, str(status))


def one_that_fails(world: World, results: Results) -> None:
    """A domain with a null in its file, which a property list can have there and not in the XML of an export. defaults
    doesn't write one, so this writes the file, and stops what has the settings in memory. macOS starts that again."""
    path = Path.home() / f"Library/Preferences/{FAILS}.plist"
    content, name = path.read_bytes(), MADE_UP.encode()
    # Python doesn't write one either: 9 is true in the file, and 0 is null
    null = plistlib.dumps({MADE_UP: True}, fmt=plistlib.FMT_BINARY).replace(name + b"\x09", name + b"\x00")
    try:
        put_file(path, null)
        check_one_that_fails(world, results)
    finally:
        put_file(path, content)


def put_file(path: Path, content: bytes) -> None:
    subprocess.run(["killall", "cfprefsd"], capture_output=True)
    path.write_bytes(content)
    subprocess.run(["killall", "cfprefsd"], capture_output=True)


def check_one_that_fails(world: World, results: Results) -> None:
    export = subprocess.run(["defaults", "export", FAILS, "-"], capture_output=True)
    results.check("a domain can't be exported", export.returncode != 0)
    before = tomllib.loads(world.saved("settings.toml"))
    change("com.apple.dock", {"orientation": "right"})
    world.kitroll("save", "--no-confirm")
    saved = tomllib.loads(world.saved("settings.toml"))
    side = saved["com.apple.dock"].get("orientation")
    results.check("a save goes on with the other domains", side == "right", str(side))
    results.check("it keeps what it had of that one", saved.get(FAILS) == before[FAILS], str(saved.get(FAILS)))
    named = {item["name"] for item in world.status()["not_saved"]}
    results.check("status names it", f"setting {FAILS}" in named, str(named))


def same(here: object, wanted: object) -> bool:
    """Whether they are equal, with the same types: to Python, 1 is also True and 1.0."""
    return repr(here) == repr(wanted)


def untouched(domain: str, settings: dict[str, object]) -> set[str]:
    return read(domain).keys() - settings.keys()


def read(domain: str) -> dict[str, Any]:
    xml = subprocess.run([*defaults(domain), "export", bare(domain), "-"], capture_output=True, check=True).stdout
    binary = subprocess.run(
        ["plutil", "-convert", "binary1", "-o", "-", "-"], input=xml, capture_output=True, check=True
    ).stdout
    found: dict[str, Any] = plistlib.loads(binary)
    return found


def change(domain: str, settings: dict[str, Any]) -> None:
    """Set these, or take away what is None."""
    for name, value in settings.items():
        if value is None:
            subprocess.run([*defaults(domain), "delete", bare(domain), name], capture_output=True)
            continue
        kind = {bool: "-bool", int: "-int", float: "-float", str: "-string"}[type(value)]
        text = str(value).lower() if isinstance(value, bool) else str(value)
        subprocess.run([*defaults(domain), "write", bare(domain), name, kind, text], check=True)


def defaults(domain: str) -> list[str]:
    return ["defaults", "-currentHost"] if domain.startswith(ONE_MAC) else ["defaults"]


def bare(domain: str) -> str:
    return domain.removeprefix(ONE_MAC)


def ids(process: str) -> set[str]:
    return set(subprocess.run(["pgrep", "-x", process], capture_output=True, text=True).stdout.split())


def restarted(process: str, before: set[str]) -> bool:
    """Whether it runs again, as another process. It waits for that."""
    end = time.monotonic() + RESTART_SECONDS
    while not (now := ids(process)) or now & before:
        if time.monotonic() > end:
            return False
        time.sleep(0.5)
    return True
