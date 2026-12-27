"""kitroll save has an app export its settings with the command in kitroll.toml, and kitroll restore has it import them
again. A command that is new or has changed isn't run before the user approves it, which --no-confirm doesn't. One that
fails waits, and so does an import after which the app still has what it had.

The app is made here. It keeps its settings in a file of its own, and has a command line that exports and imports
them, as many apps do."""

import json
import plistlib
import shutil
from pathlib import Path

from machines import MAC, Results, World

APP, IDENTIFIER = Path("/Applications/Kitroll Live Exporter.app"), "com.example.kitroll-live-exporter"
ITEM = f"export {IDENTIFIER}"
PROGRAM = APP / "Contents/MacOS/exporter"
DATABASE = "Library/Application Support/Kitroll Live Exporter/settings.db"
# What it exports starts with the name of its format, and it takes nothing without that
SCRIPT = f"""#!/bin/sh
database="$HOME/{DATABASE}"
case "$1" in
--export) {{ echo made-up-format-1; cat "$database"; }} > "$2" ;;
--import) head -n 1 "$2" | grep -q made-up-format-1 || exit 65; tail -n +2 "$2" > "$database" ;;
*) exit 64 ;;
esac
"""
SAVE, RESTORE = f"'{PROGRAM}' --export \"$KITROLL_FILE\"", f"'{PROGRAM}' --import \"$KITROLL_FILE\""
CHOSEN, OTHER = "theme=made-up-dark\nzoom=made-up-large\n", "theme=made-up-light\nzoom=made-up-small\n"


def run(world: World, results: Results) -> None:
    try:
        check(world, results)
    finally:
        shutil.rmtree(APP, ignore_errors=True)


def check(world: World, results: Results) -> None:
    make()
    world.kitroll("add", world.url, "--name", MAC, "--no-confirm")
    commands(world, SAVE, RESTORE)
    settings = world.write(DATABASE, CHOSEN)
    world.kitroll("save", "--no-confirm")
    status = world.status()
    named = ITEM in {gap["name"] for gap in status["not_saved"]}
    results.check(
        "before an approval, save --no-confirm and status only name the app", named and not ran(world), str(status)
    )
    world.kitroll("save", "--no-confirm", "--approve-commands")
    results.check("a save has what the app exported", exported(world) == f"made-up-format-1\n{CHOSEN}", exported(world))

    world.write(DATABASE, OTHER)
    world.kitroll("restore", "--no-confirm")
    here = settings.read_text(encoding="utf-8")
    results.check("a restore has the app import it", here == CHOSEN, here)
    backups = list((world.home / ".kitroll/backup").glob(f"*/data/{IDENTIFIER}/export"))
    kept = [path.read_text(encoding="utf-8") for path in backups]
    results.check("what the app had before is in the backup", kept == [f"made-up-format-1\n{OTHER}"], str(kept))
    commits = world.commits()
    world.kitroll("save", "--no-confirm")
    world.kitroll("restore", "--no-confirm")
    status = world.status()
    nothing = not status["to_save"] and not status["waiting"] and world.commits() == commits
    results.check("a second save and restore find nothing to do", nothing, str(status))

    mark = world.home / "it-ran"
    commands(world, f"touch '{mark}'; {SAVE}", RESTORE)
    world.write(DATABASE, OTHER)
    world.kitroll("save", "--no-confirm")
    waits = {item["name"] for item in world.status()["waiting"]}
    results.check("a command that changed isn't run with --no-confirm", ITEM in waits and not mark.exists(), str(waits))
    world.kitroll("save", "--no-confirm", "--approve-commands")
    saved = exported(world)
    results.check("it is run once approved", mark.exists() and saved == f"made-up-format-1\n{OTHER}", saved)

    mark.unlink()
    commands(world, SAVE, f"touch '{mark}'; exit 3  # made-up-problem")
    world.write(DATABASE, CHOSEN)
    world.kitroll("restore", "--no-confirm", fails=True)
    results.check("an import that changed isn't run with --no-confirm", not mark.exists())
    world.kitroll("restore", "--no-confirm", "--approve-commands", fails=True)
    why = reason(world)
    file = world.home / f".kitroll/repo/machines/{MAC}/data/{IDENTIFIER}/export"
    says = mark.exists() and "exit 3" in why and str(file) in why and file.is_file()
    results.check("an import that fails waits, and the reason says where the file is", says, why)
    world.kitroll("save", "--no-confirm")
    results.check("a save leaves what waits", exported(world) == f"made-up-format-1\n{OTHER}", exported(world))

    # As an app does that asks about it on the screen, where nobody answers
    commands(world, SAVE, ": made-up-import-of-nothing")
    world.kitroll("restore", "--no-confirm", "--approve-commands", fails=True)
    why = reason(world)
    says = "still exports what it did before" in why and str(file) in why
    results.check("an import that did nothing waits, though it reported no error", says, why)
    world.kitroll("save", "--no-confirm")
    results.check("a save after it leaves it too", exported(world) == f"made-up-format-1\n{OTHER}", exported(world))


def make() -> None:
    PROGRAM.parent.mkdir(parents=True)
    about = {"CFBundleIdentifier": IDENTIFIER, "CFBundleExecutable": PROGRAM.name, "CFBundlePackageType": "APPL"}
    (APP / "Contents/Info.plist").write_bytes(plistlib.dumps(about))
    PROGRAM.write_text(SCRIPT, encoding="utf-8")
    PROGRAM.chmod(0o755)


def commands(world: World, save: str, restore: str) -> None:
    """Give the app these commands in kitroll.toml, in place of those it has."""
    path = world.home / f".kitroll/repo/machines/{MAC}/kitroll.toml"
    text = path.read_text(encoding="utf-8").partition("\n[app.")[0]
    table = f"[app.{json.dumps(IDENTIFIER)}]\nsave = '''{save}'''\nrestore = '''{restore}'''\n"
    path.write_text(f"{text}\n{table}", encoding="utf-8")
    world.values |= {save, restore, "made-up-format-1"}  # none of it may be in a log


def reason(world: World) -> str:
    """Why the export waits."""
    why: str = {item["name"]: item["why"] for item in world.status()["waiting"]}.get(ITEM, "it doesn't wait")
    return why


def exported(world: World) -> str:
    return world.saved(f"data/{IDENTIFIER}/export")


def ran(world: World) -> bool:
    """Whether kitroll has run a command from kitroll.toml."""
    return "ran /bin/sh" in world.logs()
