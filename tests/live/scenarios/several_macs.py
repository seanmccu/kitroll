"""Two Macs use one settings repo and stay separate: a laptop is set up as a copy of the desktop, each saves changes of
its own, and kitroll compare takes over only what is asked for. A desktop that was wiped gets its own setup back.

This Mac plays all three, one after the other. Each has a home folder of its own, so the config file is really its own.
Settings and apps belong to the whole Mac, so before it plays another one, it is given what that one has."""

import subprocess
import tomllib
from dataclasses import dataclass, replace
from typing import Any

from machines import MAC, Results, World

from scenarios.macos_settings import change, read

LAPTOP, PROFILE = "laptop", ".zprofile"
# Small, and each installs nothing else
FORMULA, CASK = "figlet", "keycastr"
APPS = {FORMULA: "--formula", CASK: "--cask"}
DOCK, SIZE = "com.apple.dock", "largesize"
FINDER, PATH_BAR = "com.apple.finder", "ShowPathbar"
FILE_ITEM, SIZE_ITEM = f"file {PROFILE}", f"setting {DOCK} {SIZE}"
FORMULA_ITEM, CASK_ITEM, PATH_BAR_ITEM = f"brew {FORMULA}", f"cask {CASK}", f"setting {FINDER} {PATH_BAR}"


@dataclass(frozen=True)
class Setup:
    """What a Mac has, or its folder in the settings repo, of what this scenario changes."""

    profile: str  # empty if there is no such file
    apps: tuple[str, ...]  # in the order of APPS
    size: Any  # None if it isn't set
    path_bar: Any


NEW = Setup("", (), None, None)
FIRST = Setup("export EDITOR=the-first-made-up-editor\n", (FORMULA,), 71.5, None)
LAPTOPS_OWN = replace(FIRST, profile="export EDITOR=the-made-up-editor-of-the-laptop\n")
CHANGED = Setup("export EDITOR=the-second-made-up-editor\n", (FORMULA, CASK), 90.5, True)
# What the laptop takes over of that: all but the path bar
TAKEN = (FILE_ITEM, CASK_ITEM, SIZE_ITEM)
AFTER_TAKING = replace(CHANGED, path_bar=None)


def run(world: World, results: Results) -> None:
    before = read(DOCK).get(SIZE), read(FINDER).get(PATH_BAR)
    try:
        check(world, results)
    finally:
        give(world, Setup("", (), *before))
        subprocess.run(["killall", "Dock", "Finder"], capture_output=True)


def check(desktop: World, results: Results) -> None:
    give(desktop, FIRST)
    desktop.kitroll("add", desktop.url, "--name", MAC, "--no-confirm")
    desktop.keep(PROFILE)
    desktop.kitroll("save", "--no-confirm")
    results.check("the desktop saves a file, a setting and an app", saved(desktop) == FIRST, str(saved(desktop)))

    laptop = desktop.another(LAPTOP)
    start_as_a_copy(laptop, desktop, results)
    change_the_laptop(laptop, desktop, results)

    give(desktop, CHANGED)
    desktop.kitroll("save", "--no-confirm")
    results.check("the desktop saves its changes", saved(desktop) == CHANGED, str(saved(desktop)))
    take_over(laptop, desktop, results)
    set_up_again(desktop.another(MAC), results)


def start_as_a_copy(laptop: World, desktop: World, results: Results) -> None:
    desktops = desktop.tree()
    give(laptop, NEW)
    laptop.kitroll("setup", laptop.url, "--from", MAC, "--name", LAPTOP, "--no-confirm")
    results.check("a copy has the same folder as the desktop", laptop.tree() == desktops, str(saved(laptop)))
    results.check("the same command gives the laptop all of it", has(laptop) == FIRST, str(has(laptop)))
    waits = waiting(laptop)
    results.check("nothing of the copy waits", not waits, str(waits))
    results.check("the desktop's folder is as it was after the copy", desktop.tree() == desktops)


def change_the_laptop(laptop: World, desktop: World, results: Results) -> None:
    desktops = desktop.tree()
    give(laptop, LAPTOPS_OWN)
    laptop.kitroll("save", "--no-confirm")
    results.check("the laptop saves a change of its own", saved(laptop) == LAPTOPS_OWN, str(saved(laptop)))
    results.check("the desktop's folder is as it was after that", desktop.tree() == desktops)
    nothing_to_do(desktop, "the desktop", results)
    results.check("the desktop has nothing of the laptop's change", has(desktop) == FIRST, str(has(desktop)))


def take_over(laptop: World, desktop: World, results: Results) -> None:
    desktops = desktop.tree()
    give(laptop, LAPTOPS_OWN)
    laptop.kitroll("compare", MAC, *(argument for item in TAKEN for argument in ("--take", item)))
    results.check("the laptop has what it took, and nothing else", has(laptop) == AFTER_TAKING, str(has(laptop)))
    results.check("so does its folder", saved(laptop) == AFTER_TAKING, str(saved(laptop)))
    results.check("the desktop's folder is as it was after the laptop took it", desktop.tree() == desktops)
    nothing_to_do(laptop, "the laptop", results)


def set_up_again(desktop: World, results: Results) -> None:
    """The desktop was wiped: nothing of its home folder is left."""
    tree, commits = desktop.tree(), desktop.commits()
    give(desktop, NEW)
    desktop.kitroll("setup", desktop.url, "--from", MAC, "--replace", typed="n\n")
    results.check("a no to the apply leaves the wiped desktop as it is", has(desktop) == NEW, str(has(desktop)))
    waits = waiting(desktop)
    results.check("all that it had waits", waits == {*TAKEN, FORMULA_ITEM, PATH_BAR_ITEM}, str(waits))
    desktop.kitroll("save", "--no-confirm")
    results.check("a save before the apply takes nothing out", desktop.tree() == tree, str(saved(desktop)))
    results.check("the settings repo got no commit", desktop.commits() == commits)
    desktop.kitroll("apply", "--no-confirm")
    results.check("an apply brings all of it back", has(desktop) == CHANGED, str(has(desktop)))
    nothing_to_do(desktop, "the wiped desktop", results)


def nothing_to_do(mac: World, which: str, results: Results) -> None:
    tree, commits = mac.tree(), mac.commits()
    mac.kitroll("save", "--no-confirm")
    mac.kitroll("apply", "--no-confirm")
    status = mac.status()
    nothing = not status["to_save"] and not status["waiting"] and mac.commits() == commits and mac.tree() == tree
    results.check(f"a second save and apply find nothing to do on {which}", nothing, str(status))


def give(mac: World, setup: Setup) -> None:
    """Make this Mac have this, by hand, as somebody who uses it does. An empty profile leaves the file as it is."""
    if setup.profile:
        mac.write(PROFILE, setup.profile)
    here = mac.installed()
    for app, kind in APPS.items():
        if (app in setup.apps) != (app in here):
            mac.brew("install" if app in setup.apps else "uninstall", "--quiet", kind, app)
    change(DOCK, {SIZE: setup.size})
    change(FINDER, {PATH_BAR: setup.path_bar})


def has(mac: World) -> Setup:
    """What is on the Mac."""
    profile, here = mac.home / PROFILE, mac.installed()
    text = profile.read_text(encoding="utf-8") if profile.exists() else ""
    return Setup(text, tuple(app for app in APPS if app in here), read(DOCK).get(SIZE), read(FINDER).get(PATH_BAR))


def saved(mac: World) -> Setup:
    """What is in its folder in the settings repo."""
    settings, apps = tomllib.loads(mac.saved("settings.toml")), mac.saved("Brewfile")
    return Setup(
        mac.saved(f"files/{PROFILE}"),
        tuple(app for app in APPS if f'"{app}"' in apps),
        settings.get(DOCK, {}).get(SIZE),
        settings.get(FINDER, {}).get(PATH_BAR),
    )


def waiting(mac: World) -> set[str]:
    return {item["name"] for item in mac.status()["waiting"]}
