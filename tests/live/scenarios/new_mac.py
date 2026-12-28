"""setup.sh sets up a Mac without Homebrew, git or kitroll with one command: it has what the settings repo has for it.
Its window is closed twice on the way, and the next run goes on from there. One more run does nothing twice, and what it
says to run then makes the same window find kitroll.

It takes Homebrew, Xcode and Apple's command line tools away first, so no other scenario can share this Mac. CI can't
show two things. Signing in to GitHub needs a person, and the script leaves it out here, since nothing comes from
GitHub. And nobody asks for the administrator's password, since this Mac's sudo needs none."""

import os
import re
import signal
import subprocess
from collections.abc import Callable
from pathlib import Path
from urllib.request import urlopen

from machines import MAC, ROOT, Results, Stopped, World, apps, at_a_terminal, refuse_a_real_mac

from scenarios.several_macs import (
    CASK_ITEM,
    CHANGED,
    FORMULA,
    NEW,
    PATH_BAR_ITEM,
    PROFILE,
    SIZE_ITEM,
    give,
    has,
    nothing_to_do,
    saved,
)

ALONE = True
HOMEBREW, APPLES_TOOLS = Path("/opt/homebrew"), Path("/Library/Developer/CommandLineTools")
UNINSTALLER = "https://raw.githubusercontent.com/Homebrew/install/HEAD/uninstall.sh"
RUN_SECONDS = 480
LISTED = (f"brew {FORMULA}", CASK_ITEM, SIZE_ITEM, PATH_BAR_ITEM)


def run(world: World, results: Results) -> None:
    give(world, CHANGED)
    save_only_what_this_gives_it(world)
    world.kitroll("add", world.url, "--name", MAC, typed="y\n")
    world.keep(PROFILE)
    world.kitroll("save", "--no-confirm")
    results.check("the settings repo has a Mac to restore", saved(world) == CHANGED, str(saved(world)))
    tree, commits = world.tree(), world.commits()
    give(world, NEW)

    take_homebrew_away()
    world.apps = apps()  # without Xcode
    no_git = subprocess.run(["/usr/bin/xcode-select", "--print-path"], capture_output=True).returncode != 0
    results.check("this Mac has no Homebrew and no git", no_git and not HOMEBREW.exists())

    mac = world.another(MAC)
    clone = mac.home / ".kitroll/repo"
    set_up(mac, until=(HOMEBREW / "bin/brew").exists)
    results.check("the window was closed while Homebrew was being installed", not clone.exists())
    set_up(mac, until=clone.exists)
    results.check("and again before the apply was done", clone.exists() and has(mac) != CHANGED)
    set_up(mac)
    results.check("the next run gives this Mac all of it", has(mac) == CHANGED, str(has(mac)))
    results.check("its folder is as it was", mac.tree() == tree and mac.commits() == commits)

    installed = receipts()
    shown = set_up(mac)
    results.check("one more run installs nothing again", receipts() == installed)
    # mas and uv are new in the settings repo
    mac.kitroll("save", "--no-confirm")
    nothing_to_do(mac, "the new Mac", results)

    found = found_after(mac, shown.splitlines()[-1].strip())
    expected = [str(mac.home / ".local/bin/kitroll"), str(HOMEBREW / "bin/gitleaks")]
    results.check("the window finds kitroll after the line that the script ends with", found == expected, str(found))


def save_only_what_this_gives_it(mac: World) -> None:
    """Give this Mac's user an editor in which they delete all else from the list that add opens. CI's Macs come
    with many apps, and Homebrew can't always install all of them again, such as two versions of node."""
    editor = f"sed -i '' -E '/^({'|'.join(LISTED)})/!d'"
    subprocess.run(["git", "config", "--global", "core.editor", editor], env=mac.env, check=True)


def take_homebrew_away() -> None:
    """Make this Mac one that nobody has installed anything on, as far as setup.sh can see."""
    refuse_a_real_mac()  # also if somebody calls only this
    with urlopen(UNINSTALLER) as answer:
        uninstaller = answer.read().decode()
    quiet = os.environ | {"NONINTERACTIVE": "1"}
    subprocess.run(["/bin/bash", "-c", uninstaller], env=quiet, check=True, capture_output=True)
    # GitHub's Macs come with several Xcodes, each with a git
    xcodes = map(str, Path("/Applications").glob("Xcode*.app"))
    left = [str(HOMEBREW), str(APPLES_TOOLS), "/etc/paths.d/homebrew", *xcodes]
    subprocess.run(["sudo", "rm", "-rf", *left], check=True)
    subprocess.run(["sudo", "xcode-select", "--reset"], check=True)


def set_up(mac: World, until: Callable[[], bool] | None = None) -> str:
    """Run the one command of the README in a new window, with a yes to each question: whether to go on without Full
    Disk Access, and whether to apply. With until, the window is closed once that is so. Without, it has to work.
    Returns what it printed."""
    command = ["/bin/bash", "-c", script(mac.source), "setup", mac.url, "--name", mac.name]
    done = at_a_terminal(command, "y\ny\n", env=new_window(mac), cwd=mac.home, seconds=RUN_SECONDS, until=until)
    shown = f"{mac.home.name}$ setup.sh\n{done.stdout}{done.stderr}exit {done.returncode}\n"
    with (mac.folder / "kitroll.txt").open("a", encoding="utf-8") as screen:
        screen.write(shown)
    if done.returncode != (-signal.SIGHUP if until else 0):
        raise Stopped(f"setup.sh had to {'run until its window was closed' if until else 'work'}\n{shown}")
    return done.stdout


def new_window(mac: World) -> dict[str, str]:
    """What a new window has, and not what this test runs with, such as a uv of its own."""
    env = {name: value for name, value in os.environ.items() if name in ("USER", "LOGNAME", "TMPDIR", "LANG")}
    env |= {"HOME": str(mac.home), "PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "TERM": "xterm-256color"}
    return env | {"SHELL": "/bin/zsh", "SSL_CERT_FILE": str(certificates(mac))}


def found_after(mac: World, line: str) -> list[str]:
    """Where a window finds kitroll and gitleaks, once somebody ran this line in it."""
    found = mac.folder / "found"
    typed = f"command -v kitroll gitleaks > '{found}'\n"
    at_a_terminal(["/bin/zsh", "-c", line], typed, env=new_window(mac), cwd=mac.home, all_on_screen=True)
    return found.read_text(encoding="utf-8").splitlines() if found.exists() else []


def script(kitroll: Path) -> str:
    """setup.sh, but for the kitroll that it installs: that is the one under test."""
    text = (ROOT / "setup.sh").read_text(encoding="utf-8")
    changed, times = re.subn(r"^KITROLL=.*$", lambda _: f'KITROLL="{kitroll}"', text, flags=re.MULTILINE)
    if times != 1:
        raise Stopped("setup.sh doesn't name the kitroll that it installs in one line any more")
    return changed


def certificates(mac: World) -> Path:
    """What a program has to trust to reach the settings repo of this test, and everything else too."""
    both = mac.folder / "certificates.pem"
    both.write_bytes(mac.server.certificate.read_bytes() + Path("/etc/ssl/cert.pem").read_bytes())
    return both


def receipts() -> dict[Path, int]:
    """When Homebrew installed each formula and cask."""
    found = [*HOMEBREW.glob("Cellar/*/*/INSTALL_RECEIPT.json"), *HOMEBREW.glob("Caskroom/*/.metadata/*/*")]
    return {path: path.stat().st_mtime_ns for path in found}
