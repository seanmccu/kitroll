"""The window that kitroll restore runs in is closed while an app imports its settings, as when an SSH connection drops.
The import is stopped and no copy of the export is left behind. What the restore did before that doesn't wait, so the
next save takes a change to it. The rest waits, and the next restore does it."""

import shutil
import subprocess

from machines import MAC, Results, World

from scenarios.app_commands import APP, CHOSEN, DATABASE, ITEM, OTHER, RESTORE, SAVE, commands, exported, make

PROFILE = ".zprofile"
SAVED, HERE, EDITED = (f"export MADE_UP_PROFILE={value}\n" for value in ("saved", "here", "edited"))


def run(world: World, results: Results) -> None:
    try:
        check(world, results)
    finally:
        shutil.rmtree(APP, ignore_errors=True)


def check(world: World, results: Results) -> None:
    make()
    temporary = world.folder / "temporary"
    temporary.mkdir()
    world.env["TMPDIR"] = str(temporary)
    started, went_on = world.home / "started", world.home / "went-on"
    slow = f"touch '{started}'; sleep 10; touch '{went_on}'; {RESTORE}"

    world.kitroll("add", world.url, "--name", MAC, "--no-confirm")
    world.keep(PROFILE)
    commands(world, SAVE, slow)
    profile, settings = world.write(PROFILE, SAVED), world.write(DATABASE, CHOSEN)
    world.kitroll("save", "--no-confirm", "--approve-commands")
    world.write(PROFILE, HERE)
    world.write(DATABASE, OTHER)

    world.kitroll("restore", "--no-confirm", typed="", until=started.exists)
    running = subprocess.run(["ps", "-axww", "-o", "command="], capture_output=True, text=True, check=True).stdout
    results.check("the import was stopped", str(went_on) not in running and not went_on.exists())
    results.check("closing the window stops the restore", " INFO exit 130\n" in world.logs())
    left = [str(path.relative_to(temporary)) for path in temporary.glob("kitroll-*/*")]
    results.check("no copy of the app's export is left behind", started.exists() and not left, str(left))
    here = profile.read_text(encoding="utf-8")
    results.check("the config file was restored before the window was closed", here == SAVED, here)
    waits = {item["name"] for item in world.status()["waiting"]}
    results.check("only the import still waits", waits == {ITEM}, str(waits))

    world.write(PROFILE, EDITED)
    world.kitroll("save", "--no-confirm")
    has = world.saved(f"files/{PROFILE}"), exported(world)
    results.check(
        "a save takes a change to the file, and leaves what waits", has == (EDITED, f"made-up-format-1\n{CHOSEN}")
    )
    world.kitroll("restore", "--no-confirm")
    here = settings.read_text(encoding="utf-8")
    results.check("the next restore does the import", here == CHOSEN and went_on.exists(), here)

    commits = world.commits()
    world.kitroll("save", "--no-confirm")
    world.kitroll("restore", "--no-confirm")
    status = world.status()
    nothing = not status["to_save"] and not status["waiting"] and world.commits() == commits
    results.check("a second save and restore find nothing to do", nothing, str(status))
