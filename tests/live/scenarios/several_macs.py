"""Two Macs use one settings repo and stay separate: a desktop and a laptop are added to it, each saves changes of its
own, and kitroll compare takes over only what is asked for. kitroll restore gives a desktop that was wiped all of it
back.

This Mac plays all three, one after the other. Each has a home folder of its own, so the config file is really its own.
Settings and apps belong to the whole Mac, so before it plays another one, it is given what that one has."""

import subprocess
import tomllib
from collections.abc import Iterator
from contextlib import contextmanager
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
PATH_BAR_ITEM = f"setting {FINDER} {PATH_BAR}"
CASK_ITEM = f"cask {CASK}"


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
    with put_back(world):
        check(world, results)


@contextmanager
def put_back(world: World) -> Iterator[None]:
    """Give this Mac back the settings that it had, and take away the apps, however this ends."""
    before = read(DOCK).get(SIZE), read(FINDER).get(PATH_BAR)
    try:
        yield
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
    add_the_laptop(laptop, desktop, results)

    give(desktop, CHANGED)
    desktop.kitroll("save", "--no-confirm")
    results.check("the desktop saves its changes", saved(desktop) == CHANGED, str(saved(desktop)))
    take_over(laptop, desktop, results)
    set_up_again(desktop.another(MAC), results)


def add_the_laptop(laptop: World, desktop: World, results: Results) -> None:
    desktops = desktop.tree()
    give(laptop, LAPTOPS_OWN)
    laptop.kitroll("add", laptop.url, "--name", LAPTOP, "--no-confirm")
    laptop.keep(PROFILE)
    laptop.kitroll("save", "--no-confirm")
    results.check("the laptop saves what it has", saved(laptop) == LAPTOPS_OWN, str(saved(laptop)))
    results.check("the desktop's folder is as it was after that", desktop.tree() == desktops)
    nothing_to_do(desktop, "the desktop", results)
    results.check("the desktop has nothing of the laptop's", has(desktop) == FIRST, str(has(desktop)))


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
    desktop.kitroll("restore", desktop.url, "--name", MAC, "--no-confirm")
    results.check("one command gives a wiped desktop all of it back", has(desktop) == CHANGED, str(has(desktop)))
    results.check("its folder is as it was", desktop.tree() == tree and desktop.commits() == commits)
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
