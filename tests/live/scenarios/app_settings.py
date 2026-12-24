"""kitroll save puts what somebody chose in an app in the settings repo, and not the app's state or what may be private.
kitroll apply quits the app, sets it again and starts the app, which then has what was saved.

The apps are made here. One keeps a setting in memory and writes it as it quits, as many apps do: without quitting it
first, what an apply sets would be lost. The other one is sandboxed, and is started only after an apply set it."""

import plistlib
import shutil
import subprocess
import time
import tomllib
from collections.abc import Callable
from pathlib import Path

from machines import MAC, Results, World

from scenarios.macos_settings import change, read

APP, IDENTIFIER = Path("/Applications/Kitroll Live.app"), "com.example.kitroll-live"
SANDBOXED, ITS_IDENTIFIER = Path("/Applications/Kitroll Live Sandboxed.app"), "com.example.kitroll-live-sandboxed"
SECONDS = 30  # how long an app may take to start or to quit
# It notes which theme it started with
SCRIPT = """
use framework "Foundation"
use scripting additions
global theme
on run
    set store to current application's NSUserDefaults's standardUserDefaults()
    set theme to (store's stringForKey:"theme") as text
    store's setObject:theme forKey:"lastTheme"
end run
on idle
    return 5
end idle
on quit
    current application's NSUserDefaults's standardUserDefaults()'s setObject:theme forKey:"theme"
    continue quit
end quit
"""
ENTITLEMENTS = {"com.apple.security.app-sandbox": True}

PICTURES = "Pictures/Kitroll Made Up"
CHOSEN = {"theme": "made-up-dark", "zoom": 1.5, "tabs": True, "folder": str(Path.home() / PICTURES)}
IN_THE_FILE = CHOSEN | {"folder": f"~/{PICTURES}"}  # for an account with another name
SHORTCUTS = {"Zoom In": "@~z"}
LICENSE = "made-up-license-of-the-live-test"
NOT_CHOSEN = {"licenseText": LICENSE, "launchCount": 7, "NSWindow Frame Main": "0 0 800 600 0 0 1920 1080 "}


def run(world: World, results: Results) -> None:
    world.values |= {PICTURES, "made-up-dark", "made-up-light"}
    world.secrets.add(LICENSE)
    try:
        check(world, results)
    finally:
        for app, identifier in ((APP, IDENTIFIER), (SANDBOXED, ITS_IDENTIFIER)):
            quit(app, identifier)
            shutil.rmtree(app, ignore_errors=True)
            subprocess.run(["defaults", "delete", identifier], capture_output=True)


def check(world: World, results: Results) -> None:
    make(APP, IDENTIFIER)
    make(SANDBOXED, ITS_IDENTIFIER, ENTITLEMENTS)
    change(IDENTIFIER, CHOSEN | NOT_CHOSEN)
    subprocess.run(["defaults", "write", IDENTIFIER, "NSUserKeyEquivalents", "-dict", *pairs(SHORTCUTS)], check=True)
    change(ITS_IDENTIFIER, {"theme": "made-up-dark"})
    start(APP)
    world.kitroll("init", world.url, "--name", MAC, "--yes")
    saved = tomllib.loads(world.saved("settings.toml"))
    results.check("a save has what was chosen, and nothing else", saved.get(IDENTIFIER) == IN_THE_FILE, str(saved))
    data = plistlib.loads(world.saved(f"data/{IDENTIFIER}.plist").encode() or plistlib.dumps({}))
    results.check("a save has the shortcut for a menu item", data == {"NSUserKeyEquivalents": SHORTCUTS}, str(data))

    # Another theme, which the app has in memory
    quit(APP, IDENTIFIER)
    change(IDENTIFIER, {"theme": "made-up-light", "zoom": 3.5, "tabs": None})
    subprocess.run(["defaults", "delete", ITS_IDENTIFIER], check=True)
    start(APP)
    before = ids(APP)
    results.check("the app runs with another theme", bool(before) and started_with() == "made-up-light", started_with())
    world.kitroll("apply", "--yes")
    here = {name: read(IDENTIFIER).get(name) for name in CHOSEN}
    results.check("an apply sets what was saved", here == CHOSEN, str(here))
    after = ids(APP)
    results.check("the app was quit and runs again", bool(after) and not after & before, f"{before}, now {after}")
    wait(lambda: started_with() != "made-up-light")
    results.check("the app has what was saved", started_with() == "made-up-dark", started_with())
    counted = read(IDENTIFIER).get("launchCount")
    results.check("an apply leaves the app's other settings", counted == 7, str(counted))

    commits = world.commits()
    world.kitroll("save", "--yes")
    world.kitroll("apply", "--yes")
    status = world.status()
    nothing = not status["to_save"] and not status["waiting"] and world.commits() == commits and ids(APP) == after
    results.check("a second save and apply find nothing to do, and quit nothing", nothing, str(status))
    quit(APP, IDENTIFIER)
    theme = read(IDENTIFIER).get("theme")
    results.check("what was saved is still there after the app has quit", theme == "made-up-dark", str(theme))

    results.check("an apply doesn't start an app that didn't run", not ids(SANDBOXED))
    start(SANDBOXED)
    theme = started_with(ITS_IDENTIFIER)
    results.check("a sandboxed app has what was set before its first start", theme == "made-up-dark", theme)


def make(path: Path, identifier: str, entitlements: dict[str, bool] | None = None) -> None:
    subprocess.run(["osacompile", "-s", "-o", str(path), "-e", SCRIPT], check=True)
    plist = path / "Contents/Info.plist"
    plist.write_bytes(plistlib.dumps(plistlib.loads(plist.read_bytes()) | {"CFBundleIdentifier": identifier}))
    file = path.with_suffix(".entitlements")
    file.write_bytes(plistlib.dumps(entitlements or {}))
    sign = ["codesign", "--force", "--sign", "-", "--entitlements", str(file), str(path)]
    subprocess.run(sign, check=True, capture_output=True)
    file.unlink()


def pairs(items: dict[str, str]) -> list[str]:
    return [text for item in items.items() for text in item]


def start(path: Path) -> None:
    """Start an app, and wait until it has read its theme."""
    subprocess.run(["open", "-g", str(path)], check=True)
    wait(lambda: bool(ids(path)))
    time.sleep(3)


def quit(path: Path, identifier: str) -> None:
    """Quit an app as its menu does, and wait until it's gone."""
    if ids(path):
        subprocess.run(["osascript", "-e", f'tell application id "{identifier}" to quit'], capture_output=True)
        wait(lambda: not ids(path))


def started_with(identifier: str = IDENTIFIER) -> str:
    return str(read(identifier).get("lastTheme"))


def ids(path: Path) -> set[str]:
    return set(subprocess.run(["pgrep", "-f", f"^{path}/"], capture_output=True, text=True).stdout.split())


def wait(done: Callable[[], bool]) -> None:
    end = time.monotonic() + SECONDS
    while not done() and time.monotonic() < end:
        time.sleep(0.5)
