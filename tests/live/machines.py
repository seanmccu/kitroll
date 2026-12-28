"""What every scenario needs: the check that this is a throwaway Mac, the kitroll under test, a home folder with a
settings repo of its own, and the checks at the end of each scenario."""

import json
import os
import pty
import re
import select
import shutil
import signal
import subprocess
import sys
import tempfile
from collections.abc import Callable, Mapping, Sequence
from contextlib import suppress
from copy import copy
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from threading import Timer
from typing import Any

from git_server import PASSWORD, GitServer

ROOT = Path(__file__).resolve().parents[2]
MAC = "desktop"  # what the Mac is called in the settings repo, if the scenario has only one
# What a scenario needs on the Mac, by its name in Homebrew. The run installs what isn't there
NEEDS = ("gitleaks",)
APPS = (Path("/Applications"), Path.home() / "Applications")
KITROLL_SECONDS = 300  # how long one command of kitroll's may take
# Made here, so that this file has nothing that a scan of kitroll's own repo finds
TOKEN = "_".join(["ghp", sha256(b"made up").hexdigest()[:36]])

# Not passed on to kitroll: settings of the one who runs this, of git and Python, and what signs in to GitHub
LEFT_OUT = re.compile(r"(KITROLL|GIT|GH_|XDG|PYTHON).*|VIRTUAL_ENV")


def vm_flag() -> str:
    """What this computer answers to whether it is a VM: 1 if it is, and 0 on a real Mac. Nothing if it is no Mac."""
    try:
        asked = subprocess.run(["/usr/sbin/sysctl", "-n", "kern.hv_vmm_present"], capture_output=True, text=True)
    except OSError:
        return ""
    return asked.stdout.strip()


def refuse_a_real_mac() -> None:
    """Stop, unless this is a Mac in a VM. There is no way around it: settings and apps belong to the whole Mac, so a
    throwaway home folder doesn't keep them apart."""
    if vm_flag() != "1":
        raise SystemExit(
            "live test: error: nothing was run, since this isn't a Mac in a VM. The live test changes the settings and "
            "apps of the Mac it runs on, so it only runs on one that is thrown away, such as a CI job's"
        )


def prepare() -> None:
    """Install what the scenarios need and this Mac doesn't have."""
    for name in NEEDS:
        if shutil.which(name) is None:
            print(f"Installing {name} with Homebrew", flush=True)
            subprocess.run(["brew", "install", "--quiet", name], check=True)


@dataclass(frozen=True)
class Kitroll:
    """The kitroll under test."""

    command: Path
    package: Path  # the folder that its code has to come from
    about: str  # what it is, for the report
    source: Path = ROOT  # what uv can install it from: a wheel or a checkout

    @property
    def version(self) -> str:
        said = subprocess.run([self.command, "--version"], capture_output=True, text=True, check=True).stdout
        return said.removeprefix("kitroll ").strip()

    def imported_from(self, env: dict[str, str]) -> Path:
        """Where its code comes from when it runs in this environment."""
        # -P: not from the folder this runs in, as for the command
        ask = [str(self.command.with_name("python")), "-P", "-c", "import kitroll; print(kitroll.__file__)"]
        return Path(subprocess.run(ask, capture_output=True, text=True, check=True, env=env).stdout.strip())


def this_checkout() -> Kitroll:
    return Kitroll(Path(sys.executable).with_name("kitroll"), ROOT / "src/kitroll", "this checkout")


def install(wheel: Path, folder: Path) -> Kitroll:
    """Install a wheel in a venv of its own, in folder."""
    if wheel.suffix != ".whl" or not wheel.is_file():
        raise SystemExit(f"live test: error: --kitroll {wheel}: there is no such wheel")
    uv = os.environ.get("UV", "uv")
    venv = folder / "venv"
    python = venv / "bin/python"
    # Without the settings of the project this runs in
    subprocess.run([uv, "--no-config", "venv", "--quiet", "--python", sys.executable, str(venv)], check=True)
    subprocess.run([uv, "--no-config", "pip", "install", "--quiet", "--python", str(python), str(wheel)], check=True)
    return Kitroll(python.with_name("kitroll"), venv, f"the wheel {wheel.name}", wheel.resolve())


def install_as_tool(what: str, folder: Path) -> Kitroll:
    """Install a kitroll as its users do, with uv tool, but in this folder. It takes the place of the one there."""
    tools = folder / "tools"
    env = os.environ | {"UV_TOOL_DIR": str(tools), "UV_TOOL_BIN_DIR": str(folder / "commands")}
    command = [os.environ.get("UV", "uv"), "--no-config", "tool", "install", "--quiet", "--python", sys.executable]
    subprocess.run([*command, "--reinstall", what], env=env, check=True)
    return Kitroll(tools / "kitroll/bin/kitroll", tools / "kitroll", what)


class Stopped(Exception):
    """A command ended in another way than the scenario needs, so the scenario can't go on."""


class Results:
    """What a scenario checked."""

    def __init__(self) -> None:
        self.failed = 0

    def check(self, what: str, passed: bool, why: str = "") -> None:
        """why is what to show if it failed."""
        self.failed += not passed
        print(f"PASS {what}" if passed else f"FAIL {what}{f': {why}' if why else ''}", flush=True)


class World:
    """A new home folder on this Mac, with a new settings repo that git is signed in to. Settings and apps belong to the
    Mac, so the scenarios share those."""

    def __init__(self, kitroll: Kitroll) -> None:
        self._kitroll = kitroll
        self.source = kitroll.source
        self.earlier: set[str] = set()  # the versions that ran on this Mac before an update to the one under test
        self.folder = Path(tempfile.mkdtemp(prefix="kitroll-live-", dir=os.environ.get("RUNNER_TEMP")))
        self.server = GitServer(self.folder / "server")
        self.url = self.server.url
        # What may be nowhere but on this Mac, and what may be in the settings repo and not in a log
        self.secrets = {TOKEN, PASSWORD, self.server.sign_in}
        self.values: set[str] = set()
        self.apps = apps()
        self._macs: list[World] = []  # this one, and every other one that the scenario made
        self._move_in(MAC, "home")

    def another(self, name: str) -> World:
        """Another Mac with the same settings repo, called name there. It is this same Mac with a home folder of its
        own, so it has its own files and its own kitroll, and shares the settings and apps. What is checked after the
        scenario covers it too."""
        other = copy(self)
        other.earlier = set()
        other._move_in(name, name)
        return other

    def uses(self, kitroll: Kitroll) -> None:
        """Run this kitroll from now on, such as the last release until an update."""
        self._kitroll = kitroll

    def _move_in(self, name: str, folder: str) -> None:
        """Make the home folder of the Mac with this name, with a git that is signed in."""
        self.name, self.home = name, self.folder / folder
        self.home.mkdir()
        # No helper, not even the one that comes with Apple's git: with this home folder, that one asks on the screen
        # for a keychain, and waits
        (self.home / ".gitconfig").write_text(
            f'[http]\n\tsslCAInfo = {self.server.certificate}\n[http "{self.url}"]\n'
            f'\textraHeader = "Authorization: {self.server.sign_in}"\n[credential]\n\thelper =\n',
            encoding="utf-8",
        )
        # Homebrew asks cargo what it installed. In a home folder without a toolchain, rustup downloads all of Rust
        ours = {"RUSTUP_HOME": str(Path.home() / ".rustup")} | os.environ
        self.env = {name: value for name, value in ours.items() if not LEFT_OUT.fullmatch(name)} | {
            "HOME": str(self.home),
            "SSL_CERT_FILE": str(self.server.certificate),
            "MADE_UP_TOKEN": TOKEN,
        }
        self._macs.append(self)

    def write(self, name: str, text: str) -> Path:
        """Write a file in the home folder."""
        path = self.home / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        # Not a short line: it can be in a log for another reason
        self.values |= {line.strip() for line in text.splitlines() if len(line.strip()) > 10}
        return path

    def keep(self, *names: str) -> None:
        """List these config files in this Mac's kitroll.toml, as its user does."""
        path = self.home / ".kitroll/repo/machines" / self.name / "kitroll.toml"
        text = path.read_text(encoding="utf-8")
        listed = re.sub(r"^files = .*$", lambda _: f"files = {json.dumps(names)}", text, flags=re.MULTILINE)
        path.write_text(listed, encoding="utf-8")

    def kitroll(
        self,
        *arguments: str,
        fails: bool = False,
        typed: str | None = None,
        all_on_screen: bool = False,
        until: Callable[[], bool] | None = None,
    ) -> str:
        """Run kitroll, and return what it printed on standard output. It has to work, or with fails to end with an
        error. With typed, somebody is at the terminal and types that, and then Ctrl+D. With all_on_screen, standard
        output goes to that terminal too, and this returns all that the terminal showed. With until, which needs typed,
        the terminal's window is closed once that is so, and any exit code will do. What it showed is also in
        kitroll.txt, in the scenario's folder."""
        command = [str(self._kitroll.command), *arguments]
        if typed is None:
            done = subprocess.run(
                command,
                env=self.env,
                cwd=self.home,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=KITROLL_SECONDS,
            )
        else:
            done = at_a_terminal(command, typed, env=self.env, cwd=self.home, all_on_screen=all_on_screen, until=until)
        shown = f"{self.home.name}$ kitroll {' '.join(arguments)}\n{done.stdout}{done.stderr}exit {done.returncode}\n"
        with (self.folder / "kitroll.txt").open("a", encoding="utf-8") as screen:
            screen.write(shown)
        if until is None and done.returncode != (1 if fails else 0):
            raise Stopped(f"kitroll {arguments[0]} had to {'fail' if fails else 'work'}\n{shown}")
        return done.stderr if all_on_screen else done.stdout

    def brew(self, *arguments: str) -> str:
        """What Homebrew prints. It has to work."""
        done = subprocess.run(["brew", *arguments], env=self.env, capture_output=True, text=True)
        if done.returncode != 0:
            raise Stopped(f"brew {' '.join(arguments)} had to work\n{done.stdout}{done.stderr}")
        return done.stdout

    def installed(self) -> set[str]:
        """Every formula and cask that Homebrew installed."""
        return {name for kind in ("--formula", "--cask") for name in self.brew("list", "-1", kind).split()}

    def status(self) -> dict[str, Any]:
        found: dict[str, Any] = json.loads(self.kitroll("status", "--json"))
        return found

    def git(self, *arguments: str) -> bytes:
        """What a git command prints in the settings repo, on the server's side."""
        return subprocess.run(["git", "-C", str(self.server.repo), *arguments], capture_output=True, check=True).stdout

    def saved(self, name: str) -> str:
        """The text of a file in this Mac's folder of the settings repo, or nothing if it isn't there."""
        try:
            return self.git("show", f"main:machines/{self.name}/{name}").decode()
        except subprocess.CalledProcessError:
            return ""

    def tree(self) -> str:
        """What git calls this Mac's folder in the settings repo, with all that is in it. Two that are the same have the
        same name, and one that changed has another."""
        return self.git("rev-parse", f"main:machines/{self.name}").decode().strip()

    def commits(self) -> int:
        return int(self.git("rev-list", "--count", "--all"))

    def logs(self) -> str:
        return "".join(path.read_text(encoding="utf-8") for path in (self.home / ".kitroll/logs").glob("*.log"))

    def after(self, results: Results) -> None:
        """What has to be so after every scenario, whatever it did, on each of its Macs."""
        others = [other for mac in self._macs if (other := mac._other_kitroll())]
        results.check("the kitroll under test is what ran", not others, "; ".join(others))
        logs = "".join(mac.logs() for mac in self._macs)
        # All that is in it, also what no branch has any more
        repo = self.git("cat-file", "--batch-all-objects", "--batch").decode(errors="replace")
        results.check("no planted secret is in the settings repo", not _any_in(repo, self.secrets))
        results.check("no log has a planted secret or a line of a file", not _any_in(logs, self.secrets | self.values))
        gone = self.apps - apps()
        results.check("no app was removed", not gone, ", ".join(sorted(gone)))

    def _other_kitroll(self) -> str:
        """What ran on this Mac in place of the kitroll under test. Nothing if it was that one."""
        ran = set(re.findall(r"^\S+ \S+ INFO kitroll (\S+), Python ", self.logs(), flags=re.MULTILINE))
        code = self._kitroll.imported_from(self.env)
        ours = ran == self.earlier | {self._kitroll.version} and code.resolve().is_relative_to(
            self._kitroll.package.resolve()
        )
        return "" if ours else f"{', '.join(ran) or 'no log'}, from {code}, in the home folder {self.home.name}"

    def close(self, *, keep: bool) -> None:
        self.server.close()
        if keep:
            print(f"     its folder: {self.folder}", flush=True)
        else:
            shutil.rmtree(self.folder)


def at_a_terminal(
    command: Sequence[str],
    typed: str,
    *,
    env: Mapping[str, str],
    cwd: Path,
    all_on_screen: bool = False,
    seconds: float = KITROLL_SECONDS,
    until: Callable[[], bool] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run this with somebody at the terminal, who types this and then Ctrl+D. What the terminal shows counts as its
    standard error. With all_on_screen, that has its standard output too. It may take this many seconds. Once until says
    so, the terminal's window is closed, which ends all that runs in it."""
    ours, theirs = pty.openpty()
    os.write(ours, f"{typed}\x04".encode())
    with tempfile.TemporaryFile() as out:
        stdout = theirs if all_on_screen else out
        process = subprocess.Popen(
            command, env=env, cwd=cwd, stdin=theirs, stdout=stdout, stderr=theirs, start_new_session=True
        )

        def end(how: signal.Signals) -> None:
            with suppress(ProcessLookupError):
                os.killpg(process.pid, how)

        late = Timer(seconds, end, [signal.SIGKILL])
        late.start()
        shown = b""
        # Until it has ended, and not until nothing has the terminal open: what it left running may keep that
        while True:
            ended = process.poll() is not None  # before the look at the terminal, or its last words could be lost
            if until and until():
                until = None
                end(signal.SIGHUP)
            if select.select([ours], [], [], 0 if ended else 0.1)[0]:
                try:
                    text = os.read(ours, 4096)
                except OSError:  # how Linux says that nothing has it open any more
                    text = b""
                if not text:
                    break
                shown += text
            elif ended:
                break
        code = process.wait()
        late.cancel()
        os.close(theirs)  # not before: once nothing has it open, macOS soon drops what wasn't read yet
        os.close(ours)
        out.seek(0)
        said = shown.decode(errors="replace").replace("\r\n", "\n")
        return subprocess.CompletedProcess(command, code, out.read().decode(), said)


def apps() -> set[str]:
    """The apps on this Mac, by their paths."""
    return {str(path) for folder in APPS for pattern in ("*.app", "*/*.app") for path in folder.glob(pattern)}


def _any_in(text: str, parts: set[str]) -> bool:
    return any(part in text for part in parts)


def versions() -> list[str]:
    """What the scenarios ran on, for the report."""

    def said(*command: str) -> str:
        lines = subprocess.run(command, capture_output=True, text=True).stdout.splitlines()
        return lines[0].strip() if lines else "?"

    return [
        f"macOS {said('sw_vers', '-productVersion')} ({said('sw_vers', '-buildVersion')}), in a VM",
        said("brew", "--version"),
        said("git", "--version"),
        f"gitleaks {said('gitleaks', 'version')}",
    ]
