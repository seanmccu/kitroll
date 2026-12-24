"""kitroll save puts what Homebrew installed in the settings repo, and kitroll apply installs what this Mac lacks,
without uninstalling anything.

Homebrew is set to uninstall what a Brewfile doesn't name, since kitroll gives it one with only what is missing. An app
in the repo that Homebrew doesn't have must not keep the others from being installed."""

import subprocess
from pathlib import Path

from machines import MAC, Results, World

# Small, and each installs nothing else
FORMULA, CASK, APP = "figlet", "keycastr", Path("/Applications/KeyCastr.app")
LINES = {f'brew "{FORMULA}"', f'cask "{CASK}"'}
MADE_UP = "kitroll-made-up-app"


def run(world: World, results: Results) -> None:
    world.env["HOMEBREW_BUNDLE_FORCE_INSTALL_CLEANUP"] = "1"
    brew(world, "install", "--quiet", FORMULA)
    brew(world, "install", "--quiet", "--cask", CASK)
    before = installed(world)

    world.kitroll("init", world.url, "--name", MAC, "--yes")
    results.check("a save puts a formula and an app in the Brewfile", saved(world) >= LINES)

    brew(world, "uninstall", "--quiet", FORMULA)
    brew(world, "uninstall", "--quiet", "--cask", CASK)
    gone = {change["name"] for change in world.status()["to_save"]}
    results.check("status sees that both are gone", gone == {f"brew {FORMULA}", f"cask {CASK}"}, str(gone))
    world.kitroll("apply", "--yes")
    results.check("an apply installs both again", {FORMULA, CASK} <= installed(world) and APP.is_dir())
    lost = before - installed(world)
    results.check("an apply uninstalls nothing", not lost, ", ".join(sorted(lost)))

    commits = world.commits()
    world.kitroll("save", "--yes")
    world.kitroll("apply", "--yes")
    status = world.status()
    nothing = not status["to_save"] and not status["waiting"] and world.commits() == commits
    results.check("a second save and apply find nothing to do", nothing, str(status))

    brew(world, "uninstall", "--quiet", FORMULA)
    add_to_the_repo(world, f'cask "{MADE_UP}"')
    world.kitroll("apply", "--yes", fails=True)
    results.check("one that Homebrew doesn't have doesn't stop the others", FORMULA in installed(world))
    waits = [item["name"] for item in world.status()["waiting"]]
    results.check("the one that failed waits", waits == [f"cask {MADE_UP}"], str(waits))

    brew(world, "uninstall", "--quiet", "--cask", CASK)
    world.kitroll("save", "--yes")
    left = saved(world)
    results.check("a removed app leaves the repo with the next save", f'cask "{CASK}"' not in left)
    results.check("the one that failed stays in the repo", f'cask "{MADE_UP}"' in left)


def brew(world: World, *arguments: str) -> str:
    done = subprocess.run(["brew", *arguments], env=world.env, capture_output=True, text=True)
    if done.returncode != 0:
        raise RuntimeError(f"brew {' '.join(arguments)} failed\n{done.stdout}{done.stderr}")
    return done.stdout


def installed(world: World) -> set[str]:
    """Every formula and cask on this Mac."""
    return {name for kind in ("--formula", "--cask") for name in brew(world, "list", "-1", kind).split()}


def saved(world: World) -> set[str]:
    return set(world.saved("Brewfile").splitlines())


def add_to_the_repo(world: World, line: str) -> None:
    """Commit a line to this Mac's Brewfile by hand, as if it had been saved here before."""
    clone = world.home / ".kitroll/repo"
    with (clone / "machines" / MAC / "Brewfile").open("a", encoding="utf-8") as file:
        file.write(f"{line}\n")
    who = ["-c", "user.name=somebody", "-c", "user.email=somebody@example.com"]
    for command in (
        [*who, "commit", "--quiet", "--all", "--message=by hand"],
        ["push", "--quiet", "origin", "HEAD:main"],
    ):
        subprocess.run(["git", "-C", str(clone), *command], env=world.env, check=True, capture_output=True)
