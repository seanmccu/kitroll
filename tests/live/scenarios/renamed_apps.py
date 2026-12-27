"""An app that has another name in Homebrew by now is installed by the name in the settings repo, once, and then nothing
is left to do. kitroll itself, which is a tool of uv, isn't saved. An app from the App Store that mas doesn't list,
although it is in /Applications, stays in the settings repo.

Homebrew renamed the font for real. The app is made up, with a receipt as one from the App Store has, so macOS has no
App Store entry for it. Nobody is signed in to the App Store in a VM, so what mas does list isn't checked here."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

from machines import MAC, Results, World

from scenarios.apps import add_to_the_repo, saved

OLD, NEW = "font-maple", "font-maple-mono"  # small, and it installs nothing else
FROM_THE_STORE = Path("/Applications/Kitroll Made Up Store.app")
STORE_LINE = f'mas "{FROM_THE_STORE.stem}", id: 1'


def run(world: World, results: Results) -> None:
    had_mas = "mas" in world.installed()
    if not had_mas:
        world.brew("install", "--quiet", "mas")
    uv_tool(world, "install", "--python", sys.executable, str(world.source))
    try:
        check(world, results)
    finally:
        uv_tool(world, "uninstall", "kitroll")
        shutil.rmtree(FROM_THE_STORE, ignore_errors=True)
        if not had_mas:
            world.brew("uninstall", "--quiet", "mas")


def check(world: World, results: Results) -> None:
    listed = world.brew("bundle", "dump", "--file=-")
    results.check("Homebrew lists kitroll itself", 'uv "kitroll"' in listed, listed)
    world.kitroll("add", world.url, "--name", MAC, "--no-confirm")
    itself = [line for line in saved(world) if line.startswith('uv "kitroll"')]
    results.check("kitroll itself isn't saved", not itself, str(itself))

    receipt = FROM_THE_STORE / "Contents/_MASReceipt/receipt"
    receipt.parent.mkdir(parents=True)
    receipt.write_text("made up")
    add_to_the_repo(world, STORE_LINE)
    world.kitroll("save", "--no-confirm")
    results.check("an app that mas doesn't list stays in the repo while it is here", STORE_LINE in saved(world))
    shutil.rmtree(FROM_THE_STORE)
    world.kitroll("save", "--no-confirm")
    results.check("it leaves the repo once it is gone", STORE_LINE not in saved(world), str(saved(world)))

    add_to_the_repo(world, f'cask "{OLD}"')
    world.kitroll("restore", "--no-confirm")
    results.check("a cask is installed by its old name", NEW in world.installed())
    commits = world.commits()
    world.kitroll("save", "--no-confirm")
    world.kitroll("restore", "--no-confirm")
    status = world.status()
    nothing = not status["to_save"] and not status["waiting"] and world.commits() == commits
    results.check("a second save and restore find nothing to do", nothing, str(status))
    results.check("the repo has it by the old name", f'cask "{OLD}"' in saved(world), str(saved(world)))
    world.brew("uninstall", "--quiet", "--cask", NEW)
    world.kitroll("save", "--no-confirm")
    results.check("a removed one leaves the repo by that name", f'cask "{OLD}"' not in saved(world))


def uv_tool(world: World, *arguments: str) -> None:
    """Run uv tool for this home folder, with what uv itself trusts."""
    env = world.env | {"SSL_CERT_FILE": os.environ.get("SSL_CERT_FILE", "/etc/ssl/cert.pem")}
    subprocess.run([os.environ.get("UV", "uv"), "tool", *arguments, "--quiet"], env=env, check=True)
