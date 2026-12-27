"""kitroll save puts what Homebrew installed in the settings repo, and kitroll restore installs what this Mac lacks,
without uninstalling anything.

Homebrew is set to uninstall what a Brewfile doesn't name, since kitroll gives it one with only what is missing. An app
in the repo that Homebrew doesn't have must not keep the others from being installed. A line in the repo that would run
a command must not run it, since Homebrew runs a Brewfile as Ruby. A password in a tap's address must not be saved, and
a tap that needs a token which this Mac doesn't have must not keep the others from being installed."""

import subprocess
from pathlib import Path

from git_server import PASSWORD
from machines import MAC, Results, World

# Small, and each installs nothing else
FORMULA, CASK, APP = "figlet", "keycastr", Path("/Applications/KeyCastr.app")
LINES = {f'brew "{FORMULA}"', f'cask "{CASK}"'}
MADE_UP = "kitroll-made-up-app"
TAP, PRIVATE = "kitroll/made-up", "kitroll/private"
VARIABLE = "HOMEBREW_GITHUB_API_TOKEN"


def run(world: World, results: Results) -> None:
    world.env["HOMEBREW_BUNDLE_FORCE_INSTALL_CLEANUP"] = "1"
    world.brew("install", "--quiet", FORMULA)
    world.brew("install", "--quiet", "--cask", CASK)
    before = world.installed()

    world.kitroll("add", world.url, "--name", MAC, "--no-confirm")
    results.check("a save puts a formula and an app in the Brewfile", saved(world) >= LINES)

    world.brew("uninstall", "--quiet", FORMULA)
    world.brew("uninstall", "--quiet", "--cask", CASK)
    gone = {change["name"] for change in world.status()["to_save"]}
    results.check("status sees that both are gone", gone == {f"brew {FORMULA}", f"cask {CASK}"}, str(gone))
    world.kitroll("restore", "--no-confirm")
    results.check("a restore installs both again", {FORMULA, CASK} <= world.installed() and APP.is_dir())
    lost = before - world.installed()
    results.check("a restore uninstalls nothing", not lost, ", ".join(sorted(lost)))

    commits = world.commits()
    world.kitroll("save", "--no-confirm")
    world.kitroll("restore", "--no-confirm")
    status = world.status()
    nothing = not status["to_save"] and not status["waiting"] and world.commits() == commits
    results.check("a second save and restore find nothing to do", nothing, str(status))

    world.brew("uninstall", "--quiet", FORMULA)
    add_to_the_repo(world, f'cask "{MADE_UP}"')
    world.kitroll("restore", "--no-confirm", fails=True)
    results.check("one that Homebrew doesn't have doesn't stop the others", FORMULA in world.installed())
    waits = [item["name"] for item in world.status()["waiting"]]
    results.check("the one that failed waits", waits == [f"cask {MADE_UP}"], str(waits))

    ran = world.home / "ran"
    code = f'brew "{FORMULA}", args: [system("touch {ran}").to_s]'
    add_to_the_repo(world, code)
    world.brew("uninstall", "--quiet", FORMULA)
    world.kitroll("restore", "--no-confirm", fails=True)
    results.check("a line with a command doesn't run it", not ran.exists())
    results.check("the line stays in the repo, and waits", code in saved(world) and refused(world))
    results.check("the others are installed without it", FORMULA in world.installed())

    world.brew("uninstall", "--quiet", "--cask", CASK)
    world.kitroll("save", "--no-confirm")
    left = saved(world)
    results.check("a removed app leaves the repo with the next save", f'cask "{CASK}"' not in left)
    results.check("the one that failed stays in the repo", f'cask "{MADE_UP}"' in left)
    taps(world, results)


def taps(world: World, results: Results) -> None:
    """Homebrew gets no answer from either address: example.invalid is nobody's."""
    source = world.folder / "tap"
    who = ["-c", "user.name=somebody", "-c", "user.email=somebody@example.com"]
    git(world, "init", "--quiet", str(source))
    git(world, "-C", str(source), *who, "commit", "--quiet", "--allow-empty", "--message=a tap")
    world.brew("tap", TAP, f"file://{source}")
    clone = world.brew("--repository", TAP).strip()
    git(world, "-C", clone, "remote", "set-url", "origin", f"https://you:{PASSWORD}@example.invalid/tap.git")
    world.kitroll("save", "--no-confirm")
    results.check("a tap with a password in its address isn't saved", TAP not in world.saved("Brewfile"))
    left_out = [item["name"] for item in world.status()["not_saved"]]
    results.check("status names it", f"tap {TAP}" in left_out, str(left_out))
    results.check("the password isn't on the screen", PASSWORD not in world.kitroll("status"))
    world.brew("untap", TAP)

    world.env.pop(VARIABLE, None)
    reference = f'#{{ENV.fetch("{VARIABLE}")}}'
    add_to_the_repo(world, f'tap "{PRIVATE}", "https://you:{reference}@example.invalid/private.git"')
    world.brew("uninstall", "--quiet", FORMULA)
    world.kitroll("restore", "--no-confirm", fails=True)
    results.check("a tap without its token doesn't stop the others", FORMULA in world.installed())
    why = {item["name"]: item["why"] for item in world.status()["waiting"]}.get(f"tap {PRIVATE}", "")
    results.check("it waits, and the reason names the variable", VARIABLE in why, why)


def git(world: World, *arguments: str) -> None:
    subprocess.run(["git", *arguments], env=world.env, check=True, capture_output=True)


def saved(world: World) -> set[str]:
    return set(world.saved("Brewfile").splitlines())


def refused(world: World) -> bool:
    return any(item["name"].startswith("Brewfile line") for item in world.status()["waiting"])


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
