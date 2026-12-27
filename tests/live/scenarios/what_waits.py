"""kitroll restore ends with the checklist, which has what to do for what waits: close an app that runs, import by
hand what an app's own command couldn't, sign in to the App Store, and then restore again. It quits and opens no app by
itself, and Return opens the one that a step is about. A step is gone once it is done.

The apps are made here, and the one from the App Store is only a line in the Brewfile. Nothing is ever installed from
there: a VM has nobody signed in, so the answer to that question is no."""

import json
import re
import shutil
import subprocess
import time
from pathlib import Path

from machines import MAC, Results, World

from scenarios.app_settings import APP, IDENTIFIER, ids, make, quit, start
from scenarios.checklist import NOTHING_SECONDS, runs, steps, wait_for
from scenarios.macos_settings import change, read

IMPORTER, ITS_IDENTIFIER = Path("/Applications/Kitroll Live Importer.app"), "com.example.kitroll-live-importer"
DATABASE = "made-up-database"  # what the importer exports, in the home folder
SAVE, RESTORE = f'cat "$HOME/{DATABASE}" > "$KITROLL_FILE"', "exit 3  # made-up-problem"
CHOSEN, OTHER = "a-made-up-database-of-the-old-mac\n", "a-made-up-database-of-the-new-mac\n"
OWN = "Enter the made-up-license"
STORE, FROM_THE_STORE = "/System/Applications/App Store.app", "Kitroll Made Up"
CLOSE, AGAIN = f"close {APP.stem}\n", "run kitroll restore"  # the whole line: the other name starts with this one


def run(world: World, results: Results) -> None:
    world.values |= {"made-up-dark", "made-up-light", OWN, SAVE, RESTORE}  # none of it may be in a log
    subprocess.run(["killall", "App Store"], capture_output=True)
    try:
        check(world, results)
    finally:
        subprocess.run(["killall", "App Store"], capture_output=True)
        for app, identifier in ((APP, IDENTIFIER), (IMPORTER, ITS_IDENTIFIER)):
            quit(app, identifier)
            shutil.rmtree(app, ignore_errors=True)
            subprocess.run(["defaults", "delete", identifier], capture_output=True)


def check(world: World, results: Results) -> None:
    make(APP, IDENTIFIER)
    make(IMPORTER, ITS_IDENTIFIER)
    start(IMPORTER)  # as somebody who has used it. macOS then knows it by its identifier
    quit(IMPORTER, ITS_IDENTIFIER)
    change(IDENTIFIER, {"theme": "made-up-dark"})
    world.write(DATABASE, CHOSEN)
    world.kitroll("add", world.url, "--name", MAC, "--no-confirm")
    decide(world)
    world.kitroll("save", "--no-confirm", "--approve-commands")

    restore(world.another(MAC), results)
    wait_for_the_store(world, world.another("spare"), results)


def restore(wiped: World, results: Results) -> None:
    change(IDENTIFIER, {"theme": "made-up-light"})
    wiped.write(DATABASE, OTHER)
    start(APP)
    before = ids(APP)
    # A yes to the commands and to the restore, and then on to the next of the four steps without opening anything
    typed = "y\ny\n" + "n\n" * 4
    shown = wiped.kitroll("restore", wiped.url, "--name", MAC, typed=typed, all_on_screen=True, fails=True)
    waits = {item["name"] for item in wiped.status()["waiting"]}
    names = {f"setting {IDENTIFIER} theme", f"export {ITS_IDENTIFIER}"}
    results.check("what a restore couldn't get waits", waits == names, str(waits))
    listed = shown[shown.find("==> Step ") :]
    in_order = steps(shown) == 4 and are_in_order(listed, CLOSE, IMPORTER.stem, AGAIN, OWN)
    results.check("restore ends with the checklist, also after a restore that failed", in_order, shown)
    time.sleep(NOTHING_SECONDS)
    results.check("the app to close still runs", bool(before) and ids(APP) == before, str(ids(APP)))
    results.check("nothing opens without Return", not ids(IMPORTER))

    shown = wiped.kitroll("restore", "--no-confirm", fails=True)
    results.check(
        "a restore ends with how many steps are left", are_in_order(shown[-80:], "3", "kitroll checklist"), shown
    )
    wiped.kitroll("checklist", typed="n\n\nq\n", all_on_screen=True)
    results.check("Return opens the app that has to import a file", wait_for(lambda: bool(ids(IMPORTER))))
    quit(IMPORTER, ITS_IDENTIFIER)

    quit(APP, IDENTIFIER)
    left = wiped.kitroll("checklist")
    gone = steps(left) == 3 and CLOSE not in left and AGAIN in left
    results.check("the step to close an app is gone once it is closed", gone, left)
    wiped.write(DATABASE, CHOSEN)  # what the import by hand does
    shown = wiped.kitroll("restore", "--no-confirm")
    theme = read(IDENTIFIER).get("theme")
    results.check("the next restore sets what waited for that", theme == "made-up-dark", str(theme))
    results.check("it doesn't name the checklist for the user's own steps", "kitroll checklist" not in shown, shown)
    left, status = wiped.kitroll("checklist"), wiped.status()
    done = steps(left) == 1 and OWN in left and not status["waiting"] and not status["to_save"]
    results.check("only the user's own step is left then", done, f"{left}{status}")


def wait_for_the_store(world: World, spare: World, results: Results) -> None:
    folder = world.home / f".kitroll/repo/machines/{MAC}"
    with (folder / "Brewfile").open("a", encoding="utf-8") as file:
        file.write(f'mas "{FROM_THE_STORE}", id: 1\n')
    git(world, "commit", "--quiet", "--all", "--message", "Add an app from the App Store")
    git(world, "push", "--quiet", "origin", "HEAD")

    spare.write(DATABASE, CHOSEN)
    # A yes to the commands, and a no to the restore
    shown = spare.kitroll("restore", spare.url, "--name", MAC, typed="y\nn\n", all_on_screen=True)
    results.check("after a no, there is no checklist", not steps(shown), shown)
    # mas would wait for a sign-in, so without one kitroll doesn't start it. A yes to the restore, and a no to that
    shown = spare.kitroll("restore", typed="y\nn\n", all_on_screen=True)
    asked = "signed in to the App Store" in shown and "FAIL" not in shown
    results.check("a restore asks about the App Store, and goes on without it", asked, shown)
    waits = {item["name"] for item in spare.status()["waiting"]}
    results.check("its app waits, and nothing else", waits == {f"mas {FROM_THE_STORE}"}, str(waits))
    left = spare.kitroll("checklist")
    first = left[left.find("==> Step 1 ") : left.find("==> Step 2 ")]
    named = steps(left) == 3 and are_in_order(first, "App Store", FROM_THE_STORE)
    results.check("to sign in to the App Store is the first step", named, left)
    results.check("the App Store isn't open before Return", not runs(STORE))
    spare.kitroll("checklist", typed="\nq\n", all_on_screen=True)
    results.check("Return opens the App Store", wait_for(lambda: runs(STORE)))


def decide(world: World) -> None:
    """Write a step of the user's own and the importer's commands in kitroll.toml."""
    path = world.home / f".kitroll/repo/machines/{MAC}/kitroll.toml"
    text = path.read_text(encoding="utf-8")
    text = re.sub(r"^steps = .*$", lambda _: f"steps = {json.dumps([OWN])}", text, flags=re.MULTILINE)
    table = f"[app.{json.dumps(ITS_IDENTIFIER)}]\nsave = '''{SAVE}'''\nrestore = '''{RESTORE}'''\n"
    path.write_text(f"{text}\n{table}", encoding="utf-8")


def git(world: World, *arguments: str) -> None:
    """Run git in this Mac's clone of the settings repo, as its user can."""
    who = ("-c", "user.name=Made Up", "-c", "user.email=made-up@example.com")
    command = ["git", "-C", str(world.home / ".kitroll/repo"), *who, *arguments]
    subprocess.run(command, env=world.env, check=True, capture_output=True)


def are_in_order(text: str, *parts: str) -> bool:
    places = [text.find(part) for part in parts]
    return -1 not in places and places == sorted(places)
