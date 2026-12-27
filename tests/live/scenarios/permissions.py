"""kitroll save puts in the checklist what somebody allowed the apps on this Mac, such as Accessibility. It leaves out
what was refused, and what was allowed to an app that is gone, to a program and to one of Apple's apps. On a Mac where
it isn't allowed, it is a step for a person: kitroll never changes macOS's record.

This is also that person. With sudo, it writes in the record what System Settings would, only about apps that are made
up here, and takes it out again. That needs a VM like CI's, with System Integrity Protection off and Full Disk Access
for what runs in it. System extensions can't be shown: somebody has to approve one on the screen."""

import json
import os
import shutil
import subprocess
import tomllib
from collections.abc import Mapping
from pathlib import Path

from machines import MAC, Results, World

from scenarios import Skip
from scenarios.apps_by_hand import make_up

RECORD = Path("/Library/Application Support/com.apple.TCC/TCC.db")
NAMES = {
    "accessibility": "kTCCServiceAccessibility",
    "full_disk_access": "kTCCServiceSystemPolicyAllFiles",
    "input_monitoring": "kTCCServiceListenEvent",
    "screen_recording": "kTCCServiceScreenCapture",
}
REFUSED, ALLOWED = 0, 2
START = "com.example.kitroll-live-"  # of the identifier of every app that is made up here
VIEWER, EDITOR, GONE = f"{START}viewer", f"{START}editor", f"{START}gone"
APPS = {app: Path(f"/Applications/Kitroll Live {app.removeprefix(START).capitalize()}.app") for app in (VIEWER, EDITOR)}


def run(world: World, results: Results) -> None:
    if not os.access(RECORD, os.R_OK):
        raise Skip("what runs here has no Full Disk Access, so it can't read macOS's record of permissions")
    if "disabled" not in subprocess.run(["csrutil", "status"], capture_output=True, text=True).stdout:
        raise Skip("System Integrity Protection is on, so nothing but System Settings can allow an app something")
    try:
        check(world, results)
    finally:
        in_record(f"DELETE FROM access WHERE client LIKE '{START}%'")
        for path in APPS.values():
            shutil.rmtree(path, ignore_errors=True)


def check(world: World, results: Results) -> None:
    for app, path in APPS.items():
        make_up(path, app)
    decide("accessibility", {VIEWER: ALLOWED, EDITOR: ALLOWED, GONE: ALLOWED})
    decide("screen_recording", {VIEWER: ALLOWED, EDITOR: REFUSED})
    decide("input_monitoring", {VIEWER: REFUSED, GONE: ALLOWED})
    others = [line for line in look() if START not in line and line.endswith(f"|{ALLOWED}")]
    world.kitroll("add", world.url, "--name", MAC, "--no-confirm")
    both, viewer = {app: APPS[app].stem for app in (EDITOR, VIEWER)}, {VIEWER: APPS[VIEWER].stem}
    wanted = {"accessibility": both, "screen_recording": viewer}
    results.check("a save has what was allowed, and nothing else", saved(world) == wanted, str(saved(world)))
    # Without any, the check before this shows less. The image of CI's VM has some
    results.check("this Mac has allowed something to a program or one of Apple's apps", bool(others))
    status = world.status()
    shown = json.dumps(status)
    unnamed = GONE not in shown and "permission input_monitoring" not in shown and not status["to_save"]
    results.check("status names nothing that was refused, or of the app that is gone", unnamed, shown)

    decide("accessibility", {VIEWER: REFUSED, EDITOR: REFUSED})
    record = look()
    world.kitroll("restore", "--no-confirm")
    names = {f"permission accessibility {app}" for app in (VIEWER, EDITOR)}
    results.check("on a Mac where it isn't allowed, it waits for a person", waits(world) == names, str(waits(world)))
    listed = world.kitroll("checklist")
    step = listed.partition("==> Step 1 of 1: ")[2]
    one = "Accessibility" in step and all(APPS[app].stem in step for app in (VIEWER, EDITOR))
    results.check("the checklist has one step for both apps", one, listed)
    world.kitroll("save", "--no-confirm")
    results.check("a save leaves it in the checklist", saved(world) == wanted, str(saved(world)))
    results.check("kitroll changed nothing in macOS's record", look() == record)

    commits = world.commits()
    decide("accessibility", {VIEWER: ALLOWED, EDITOR: ALLOWED})
    world.kitroll("save", "--no-confirm")
    world.kitroll("restore", "--no-confirm")
    nothing = not waits(world) and not world.status()["to_save"] and world.commits() == commits
    results.check("once a person has allowed it, a save and a restore find nothing to do", nothing)

    decide("screen_recording", {VIEWER: REFUSED})
    shutil.rmtree(APPS[EDITOR])
    world.kitroll("save", "--no-confirm")
    left = saved(world) == {"accessibility": viewer}
    results.check("what is taken back leaves the checklist, and so does an app that is gone", left, str(saved(world)))


def decide(name: str, apps: Mapping[str, int]) -> None:
    """Allow or refuse apps something, as a person does in System Settings."""
    columns = "service, client, client_type, auth_value, auth_reason, auth_version"
    rows = ", ".join(f"('{NAMES[name]}', '{app}', 0, {value}, 4, 1)" for app, value in apps.items())
    in_record(f"INSERT OR REPLACE INTO access ({columns}) VALUES {rows}")


def in_record(statement: str) -> None:
    subprocess.run(["sudo", "-n", "sqlite3", str(RECORD), statement], check=True, capture_output=True)


def look() -> list[str]:
    """What the record has of the four permissions: a line for each entry, with the decision at its end."""
    services = ", ".join(f"'{service}'" for service in NAMES.values())
    query = f"SELECT service, client, client_type, auth_value FROM access WHERE service IN ({services}) ORDER BY 1, 2"
    asked = ["sqlite3", "-readonly", str(RECORD), query]
    return subprocess.run(asked, check=True, capture_output=True, text=True).stdout.splitlines()


def saved(world: World) -> dict[str, object]:
    """The tables of permissions in the checklist, each with the apps by their identifiers."""
    found = tomllib.loads(world.saved("checklist.toml"))
    return {name: table for name, table in found.items() if name in NAMES}


def waits(world: World) -> set[str]:
    return {item["name"] for item in world.status()["waiting"]}
