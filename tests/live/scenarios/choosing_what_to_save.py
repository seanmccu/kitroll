"""kitroll add-mac opens a list of what it is going to save in the user's editor. What they delete there is never saved:
not by add-mac, and not by a later save. If they delete all of it, nothing is saved and the Mac isn't set up.

The editor is sed, set in git's settings as a user does, and somebody at a terminal answers the question after it."""

import subprocess
import tomllib

from machines import MAC, Results, World

from scenarios.macos_settings import change, read

DOCK, SIZE = "com.apple.dock", "largesize"
FINDER, PATH_BAR = "com.apple.finder", "ShowPathbar"
LEFT_OUT = f"setting {FINDER} {PATH_BAR}"


def run(world: World, results: Results) -> None:
    before = read(DOCK).get(SIZE), read(FINDER).get(PATH_BAR)
    try:
        check(world, results)
    finally:
        change(DOCK, {SIZE: before[0]})
        change(FINDER, {PATH_BAR: before[1]})
        subprocess.run(["killall", "Dock", "Finder"], capture_output=True)


def check(world: World, results: Results) -> None:
    change(DOCK, {SIZE: 71.5})
    change(FINDER, {PATH_BAR: True})

    delete_in_the_editor(world, "^[^#]")
    world.kitroll("add-mac", world.url, "--name", MAC, typed="y\n")
    unused = world.commits() == 0 and not (world.home / ".kitroll/repo").exists()
    results.check("an empty list saves nothing, and leaves a Mac that isn't set up", unused)

    delete_in_the_editor(world, f"^{LEFT_OUT}")
    world.kitroll("add-mac", world.url, "--name", MAC, typed="y\n")
    settings = tomllib.loads(world.saved("settings.toml"))
    results.check("what stays in the list is saved", settings.get(DOCK, {}).get(SIZE) == 71.5, str(settings))
    results.check("what the user deleted isn't", PATH_BAR not in settings.get(FINDER, {}), str(settings))
    skip = tomllib.loads(world.saved("kitroll.toml"))["skip"]
    results.check("it is under skip in kitroll.toml", skip == [LEFT_OUT], str(skip))

    tree, commits = world.tree(), world.commits()
    change(FINDER, {PATH_BAR: False})
    world.kitroll("save", "--no-confirm")
    world.kitroll("apply", "--no-confirm")
    status = world.status()
    nothing = not status["to_save"] and not status["waiting"] and world.commits() == commits and world.tree() == tree
    results.check("a second save and apply find nothing to do, also after it changed", nothing, str(status))
    results.check("the apply left it alone", read(FINDER).get(PATH_BAR) is False)


def delete_in_the_editor(world: World, lines: str) -> None:
    """Give this Mac's user an editor in which they delete the lines that this regular expression finds."""
    editor = f"sed -i '' '/{lines}/d'"
    subprocess.run(["git", "config", "--global", "core.editor", editor], env=world.env, check=True)
