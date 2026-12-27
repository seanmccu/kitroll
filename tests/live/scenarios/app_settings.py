"""kitroll save puts what somebody chose in an app in the settings repo, and not the app's state or what may be private.
kitroll restore leaves an app alone while it runs, and sets what was saved once somebody has quit it. A backup has what
that replaces, also a value that a save leaves out.

The apps are made here. One keeps a setting in memory and writes it as it quits, as many apps do: what a restore sets
before that would be lost. The other one is sandboxed, and is started only after a restore set it."""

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
LICENSE, PASSWORD = "made-up-license-of-the-live-test", "made-up-horse"
PRIVATE = "made-up-person@example.com"  # what the theme is called just before a restore, so that a save leaves it out
NOT_CHOSEN = {
    "licenseText": LICENSE,
    "proxyPass": PASSWORD,
    "launchCount": 7,
    "NSWindow Frame Main": "0 0 800 600 0 0 1920 1080 ",
}


def run(world: World, results: Results) -> None:
    world.values |= {PICTURES, "made-up-dark", "made-up-light"}
    world.secrets |= {LICENSE, PASSWORD, PRIVATE}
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
    world.kitroll("add", world.url, "--name", MAC, "--no-confirm")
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
    stored = read(IDENTIFIER)
    shown = world.kitroll("restore", "--no-confirm", fails=True)
    results.check("a restore names the app that runs", f"!! {APP.stem} is running" in shown, shown)
    same = ids(APP) == before and read(IDENTIFIER) == stored
    results.check("a restore changes nothing of an app that runs", same, str(read(IDENTIFIER)))
    waits = {item["name"] for item in world.status()["waiting"]}
    names = {f"setting {IDENTIFIER} {name}" for name in ("theme", "zoom", "tabs")}
    results.check("the settings of an app that runs wait", waits == names, str(waits))
    theme = read(ITS_IDENTIFIER).get("theme")
    results.check("an app that doesn't run has what was saved", theme == "made-up-dark", str(theme))

    quit(APP, IDENTIFIER)
    commits = world.commits()
    world.kitroll("save", "--no-confirm")
    results.check("a save doesn't take what the app wrote as it quit", world.commits() == commits, world.tree())
    change(IDENTIFIER, {"theme": PRIVATE})
    world.kitroll("restore", "--no-confirm")
    backup = max((world.home / ".kitroll/backup").iterdir())
    kept = tomllib.loads((backup / "settings.toml").read_text(encoding="utf-8")).get(IDENTIFIER)
    results.check("the backup has what was replaced", kept == {"theme": PRIVATE, "zoom": 3.5}, str(kept))
    results.check("only the user can open the backup", backup.stat().st_mode & 0o777 == 0o700)
    here = {name: read(IDENTIFIER).get(name) for name in CHOSEN}
    results.check("a restore sets what was saved once the app has quit", here == CHOSEN, str(here))
    counted = read(IDENTIFIER).get("launchCount")
    results.check("a restore leaves the app's other settings", counted == 7, str(counted))
    results.check("a restore starts no app", not ids(APP) and not ids(SANDBOXED))
    start(APP)
    results.check("the app starts with what was saved", started_with() == "made-up-dark", started_with())

    world.kitroll("save", "--no-confirm")
    world.kitroll("restore", "--no-confirm")
    status = world.status()
    nothing = not status["to_save"] and not status["waiting"] and world.commits() == commits
    results.check("a second save and restore find nothing to do, also while the app runs", nothing, str(status))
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
