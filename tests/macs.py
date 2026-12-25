"""Macs for the tests of the commands: each has a home folder of its own, and all share one settings repo, a bare git
repo on the disk. git and the shell are the real ones. Homebrew, gitleaks, the programs that read or change settings and
the check that the repo is private are stand-ins."""

import io
import json
import os
import shutil
import subprocess
import sys
from collections.abc import Mapping, Sequence
from contextlib import redirect_stdout
from pathlib import Path

import defaults
import pytest
from brew import Brew
from defaults import Defaults
from desktop import Desktop
from privacy import Privacy
from system import System
from terminal import Terminal

from kitroll import apps, cli, permissions, preferences, waiting
from kitroll.home import Home
from kitroll.runner import Completed, SubprocessRunner

URL = "https://example.com/you/my-macs.git"
# What the stand-in for gitleaks takes for a secret
SECRET = "made-up-5ecret"


class Programs(SubprocessRunner):
    """Runs git, and the commands that a test puts in kitroll.toml, and answers for the other programs."""

    desktop = Desktop()  # what runs on the Mac that kitroll runs on now

    def run(
        self,
        args: Sequence[str],
        *,
        input: bytes = b"",
        env: Mapping[str, str] | None = None,
        cwd: Path | None = None,
        timeout: float | None = None,
        check: bool = True,
    ) -> Completed:
        if args[0] in ("git", "/bin/sh"):
            return super().run(args, input=input, env=env, cwd=cwd, timeout=timeout, check=check)
        system = System(Path(os.environ["HOME"]))
        if system.knows(args):
            return system.run(args)
        if args[0] == "brew":
            return Brew(Path(os.environ["HOME"])).run(args, input=input, env=env, check=check)
        if args[0] in defaults.PROGRAMS:
            return Defaults(Path(os.environ["HOME"])).run(args, input=input, check=check)
        if args[0] == "osascript":
            return self.desktop.run(args, input=input, timeout=timeout)
        if args[0] == "open":
            return self.desktop.open(args, timeout=timeout)
        assert args[0] == "gitleaks", f"no test may run {args[0]}"
        assert cwd is not None
        staged = super().run(["git", "diff", "--cached", "--name-only", "-z", "--diff-filter=d"], env=env, cwd=cwd)
        found = [name for name in staged.stdout.decode().split("\0") if name and SECRET in (cwd / name).read_text()]
        leaks = [{"Fingerprint": f"{name}:made-up:1"} for name in found]
        return Completed(3 if leaks else 0, json.dumps(leaks).encode(), "")


class GitHub:
    """The settings repo, and the programs on every Mac."""

    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.tmp_path, self.monkeypatch = tmp_path, monkeypatch
        self.path = tmp_path / "my-macs.git"
        self.why_not_private: list[str | None] = []  # the next answers. After them, it is private
        subprocess.run(["git", "init", "--quiet", "--bare", "--initial-branch=main", str(self.path)], check=True)
        monkeypatch.setattr(cli, "SubprocessRunner", Programs)
        monkeypatch.setattr(cli, "why_not_private", self.is_private)
        # Neither this Mac's git settings nor what a git hook sets may matter
        monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
        monkeypatch.delenv("GIT_CONFIG_GLOBAL", raising=False)

    def is_private(self, _: str) -> str | None:
        return self.why_not_private.pop(0) if self.why_not_private else None

    def git(self, *arguments: str) -> str:
        return subprocess.run(["git", "-C", str(self.path), *arguments], capture_output=True, text=True).stdout

    def files(self, folder: str = "") -> dict[str, str]:
        """What is in the repo, or in one Mac's folder: each file with its text."""
        prefix = f"machines/{folder}/" if folder else ""
        names = [name for name in self.git("ls-tree", "-r", "-z", "--name-only", "main").split("\0") if name]
        return {
            name.removeprefix(prefix): self.git("show", f"main:{name}") for name in names if name.startswith(prefix)
        }

    def edit(self, name: str, text: str | None) -> None:
        """Change a file in the repo by hand, as somebody does on GitHub's page. None deletes it."""
        clone = self.tmp_path / "by-hand"
        subprocess.run(["git", "clone", "--quiet", str(self.path), str(clone)], check=True)
        (clone / name).parent.mkdir(parents=True, exist_ok=True)
        if text is None:
            (clone / name).unlink()
        else:
            (clone / name).write_text(text, encoding="utf-8")
        who = ["-c", "user.name=somebody", "-c", "user.email=somebody@example.com", "-c", "commit.gpgsign=false"]
        for command in (
            ["add", "--all"],
            ["commit", "--quiet", "-m", "by hand"],
            ["push", "--quiet", "origin", "HEAD:main"],
        ):
            subprocess.run(["git", "-C", str(clone), *who, *command], check=True)
        shutil.rmtree(clone)

    def commits(self) -> list[str]:
        """The subject of each commit, the newest first."""
        return self.git("log", "--format=%s", "main").splitlines()


def changing(command: str) -> str:
    """An editor for Machine.run: this shell command gets the file, and what it prints is what the user saves."""
    return f'change() {{ {{ {command}; }} < "$1" > "$1.new"; mv "$1.new" "$1"; }}; change'


class Machine:
    """One Mac."""

    def __init__(self, github: GitHub, name: str) -> None:
        self.github, self.name = github, name
        self.user = github.tmp_path / name
        self.user.mkdir()
        # git goes to the repo on the disk when it is given the URL
        self.write(".gitconfig", f'[url "{github.path}"]\n\tinsteadOf = {URL}\n')
        self.home = Home(self.user / ".kitroll")
        self.folder = self.home.repo / "machines" / name
        self.brew = Brew(self.user)
        self.system = System(self.user)
        self.privacy = Privacy(self.user)
        self.defaults = Defaults(self.user)
        self.desktop = Desktop()
        self.applications = self.user / "Applications"  # in place of /Applications
        self.applications.mkdir()

    def write(self, name: str, text: str = "x") -> Path:
        path = self.user / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def keep(self, *names: str, skip: Sequence[str] = ()) -> None:
        """List these files in kitroll.toml."""
        self.folder.mkdir(parents=True, exist_ok=True)
        text = f"files = {json.dumps(names)}\nskip = {json.dumps(list(skip))}\n"
        (self.folder / "kitroll.toml").write_text(text, encoding="utf-8")

    def run(self, *argv: str, typed: str | None = None, editor: str = "", all_on_screen: bool = False) -> int:
        """Run kitroll here. With typed, the user is at a terminal and types that. editor is what they do in
        their editor: a command for the shell, which gets the path of the file after it. With all_on_screen, standard
        output goes to the terminal too, and not to capsys."""
        patch = self.github.monkeypatch
        patch.setenv("HOME", str(self.user))
        patch.setattr(apps, "APPLICATIONS", self.applications)
        patch.setattr(permissions, "RECORD", self.privacy.record)
        patch.setattr(preferences, "HOME", self.user)
        patch.setattr(Programs, "desktop", self.desktop)
        with patch.context() as terminal:
            self.screen = Terminal()
            if editor:
                terminal.setenv("GIT_EDITOR", editor)
            if typed is not None:
                terminal.setattr(sys, "stdin", Terminal(typed))
                terminal.setattr(sys, "stderr", self.screen)
                if all_on_screen:
                    terminal.setattr(sys, "stdout", self.screen)
            return cli.main(argv)

    def take_over(self) -> None:
        """Set this Mac up as the one that the repo has by its name, with a no to the apply. So all of it waits."""
        with redirect_stdout(io.StringIO()):
            self.run("restore-mac", URL, "--name", self.name, typed="n\nn\n")
        assert self.home.repo.exists() and waiting.read(self.home.waiting) is None

    def log(self) -> str:
        return "".join(path.read_text(encoding="utf-8") for path in self.home.logs.glob("*.log"))
