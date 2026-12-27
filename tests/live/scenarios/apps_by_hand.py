"""An app that was installed by hand comes back from Homebrew if it has a cask for it, and is left to a person if not.
kitroll status also says where the settings of the first one can be, from Homebrew's real data about it.

One real app is put in /Applications without Homebrew's knowledge, and one is made up. Neither is ever started, so
neither has a setting."""

import plistlib
import shutil
from pathlib import Path

from machines import MAC, Results, World

CASK, REAL, ITS_IDENTIFIER = "itsycal", Path("/Applications/Itsycal.app"), "com.mowglii.ItsycalApp"
PLACE = f"Library/Application Support/{ITS_IDENTIFIER}"  # its zap step in Homebrew's data has this one
IDENTIFIER, MADE_UP = "com.example.kitroll-made-up", Path("/Applications/Kitroll Made Up.app")
DOWNLOAD, TOOL = f"app {IDENTIFIER}", "kitroll-made-up-tool"


def run(world: World, results: Results) -> None:
    world.brew("install", "--quiet", "--cask", CASK)
    aside = world.folder / REAL.name
    shutil.copytree(REAL, aside, symlinks=True)
    world.brew("uninstall", "--quiet", "--cask", CASK)
    shutil.move(aside, REAL)
    make_up()
    world.write(f".local/bin/{TOOL}", "#!/bin/sh\n").chmod(0o755)
    world.write(f"{PLACE}/settings.json", "{}\n")

    world.kitroll("add", world.url, "--name", MAC, "--no-confirm")
    results.check("the one with a cask is saved as that", f'cask "{CASK}"' in world.saved("Brewfile").splitlines())
    line = f'"{IDENTIFIER}" = "{MADE_UP.stem}"'
    results.check("the other one is in the checklist", line in world.saved("checklist.toml").splitlines())
    unsaved = {item["name"]: item["advice"] for item in world.status()["not_saved"]}
    named = {DOWNLOAD, f"tool {TOOL}"} <= unsaved.keys()
    results.check("status asks for its page, and names a tool", named, str(unsaved))
    where = unsaved.get(f"setting {ITS_IDENTIFIER}", "")
    results.check("status says where the settings of the first one can be", where.endswith(f" ~/{PLACE}"), where)
    where = unsaved.get(f"setting {IDENTIFIER}", "")
    results.check("status names the other one without a place", bool(where) and "~" not in where, where)
    world.kitroll("restore", "--no-confirm")
    results.check("an app that is there isn't installed again", CASK not in world.installed())

    shutil.rmtree(REAL)
    shutil.rmtree(MADE_UP)
    world.kitroll("restore", "--no-confirm")
    results.check("a restore gets the first one from Homebrew", CASK in world.installed() and REAL.is_dir())
    waits = {item["name"]: item["why"] for item in world.status()["waiting"]}
    results.check(
        "the other one waits for a person", "download" in waits.get(DOWNLOAD, "") and len(waits) == 1, str(waits)
    )
    make_up()
    results.check("it no longer waits once it is there", not world.status()["waiting"])

    shutil.rmtree(MADE_UP)
    world.brew("uninstall", "--quiet", "--cask", CASK)


def make_up(path: Path = MADE_UP, identifier: str = IDENTIFIER) -> None:
    contents = path / "Contents"
    contents.mkdir(parents=True)
    (contents / "Info.plist").write_bytes(plistlib.dumps({"CFBundleIdentifier": identifier}))
