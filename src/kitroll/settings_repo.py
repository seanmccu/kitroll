"""This Mac's clone of the settings repo, and everything kitroll asks git to do there."""

import json
import os
import shutil
from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import datetime
from pathlib import Path

from kitroll.errors import KitrollError
from kitroll.remote import url_problem
from kitroll.runner import CommandFailed, Completed, NotInstalled, Runner

MACHINES = "machines"
MAC_FILE = "kitroll.toml"  # the one file in a Mac's folder that its user writes. kitroll writes the others
BRANCH = "main"
UPSTREAM = f"refs/remotes/origin/{BRANCH}"  # GitHub's main, as of the last fetch or push
EMAIL = "kitroll@localhost"

# How long a git command that uses the network may take: enough for a slow line, and to approve a key in a password
# manager
NETWORK_SECONDS = 120
PUSHES = 3  # how often a push is tried, when other Macs keep pushing in between
LEAKS = 3  # the exit code gitleaks is given for a secret. It ends with 1 for its own errors

ALWAYS = {
    # None of the user's hooks run in the clone, also not those a clone gets from their template
    "GIT_CONFIG_COUNT": "2",
    "GIT_CONFIG_KEY_0": "core.hooksPath",
    "GIT_CONFIG_VALUE_0": os.devnull,
    # Nor is a file ignored there because they ignore it everywhere. git reads ~/.config/git/ignore without being told
    "GIT_CONFIG_KEY_1": "core.excludesFile",
    "GIT_CONFIG_VALUE_1": os.devnull,
}
# The user's own git settings are for their projects: signing, line endings, and colors, with which gitleaks finds
# nothing. Only what uses the network needs them, to sign in
OWN_SETTINGS = {**ALWAYS, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
# Nor is the user's own config for gitleaks for this repo: one with only their own rules would find nothing here
NO_OWN_RULES = {"GITLEAKS_CONFIG": "", "GITLEAKS_CONFIG_TOML": ""}
# git and ssh fail when they would have to ask for a password. The user's git has to be signed in already
ASK_NOTHING = {**ALWAYS, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never", "SSH_ASKPASS_REQUIRE": "never"}

# In the clone's own .git/info, which is never committed and wins over a .gitattributes in the repo
INFO = {
    # git changes nothing in a file: no line endings, no $Id$ and no encoding. And with diff, gitleaks sees what is in
    # every file, and skips none as binary
    "attributes": "* -text -ident !working-tree-encoding diff\n",
    # Finder leaves these where somebody looked, and they are nobody's work
    "exclude": ".DS_Store\n",
}


class SecretFound(KitrollError):
    """gitleaks found what looks like a secret. where is the place of each, in the form that gitleaks' own ignore file
    takes. advice is what to do about it, which depends on the Mac that it comes from."""

    def __init__(
        self,
        where: Sequence[str],
        advice: str = f"Take it out on this Mac, or leave it out in {MAC_FILE}. If it is no secret, add that line to "
        ".gitleaksignore in the settings repo, and commit and push it",
    ) -> None:
        super().__init__(
            "gitleaks found what looks like a secret, so nothing was saved. This is where, as file:rule:line:"
            f"{_listed(where)}\n{advice}"
        )
        self.where = where


class SettingsRepo:
    """The clone. A Mac's own folder in it is machines/<name>: every method that takes a Mac changes only that one."""

    def __init__(self, path: Path, runner: Runner, why_not_private: Callable[[str], str | None]) -> None:
        self.path = path = path.absolute()
        self._runner = runner
        self._why_not_private = why_not_private
        # Said outright, so that git never looks for a repo further up, such as one the home folder is in
        self._here = {
            "GIT_DIR": str(path / ".git"),
            "GIT_WORK_TREE": str(path),
            "GIT_INDEX_FILE": str(path / ".git/index"),
        }

    def folder(self, mac: str) -> Path:
        """This Mac's folder. It doesn't have to be there yet."""
        return self.path / _inside(mac)

    def url(self) -> str:
        """The URL that the repo was cloned from."""
        return self._git("config", "--get", "remote.origin.url").strip()

    def macs(self) -> list[str]:
        """The Macs in the repo, by name."""
        return sorted(file.parent.name for file in (self.path / MACHINES).glob(f"*/{MAC_FILE}"))

    def clone(self, url: str) -> None:
        """Clone the repo, which can be empty, after checking that kitroll takes the URL and that the repo is private.
        If it can't be cloned, nothing is left behind."""
        if self.path.exists():
            raise KitrollError(f"{self.path} is there already")
        problem = url_problem(url)
        if problem:
            raise KitrollError(problem)
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        # The URL git really uses, which the user's git settings can change
        real_url = self._online("ls-remote", "--get-url", "--", url, cwd=self.path.parent).stdout
        self._check_private([os.fsdecode(real_url).strip()])
        try:
            clone = ("clone", "--quiet", "--no-checkout", "--origin=origin", "--", url, str(self.path))
            self._online(*clone, cwd=self.path.parent)
            info = self.path / ".git/info"
            info.mkdir(exist_ok=True)
            for name, text in INFO.items():
                (info / name).write_text(text)
            self._git("symbolic-ref", "HEAD", f"refs/heads/{BRANCH}")
            if self._id(UPSTREAM):
                self._git("reset", "--quiet", "--hard", UPSTREAM)
            elif self._git("for-each-ref", "refs/remotes/origin"):
                raise KitrollError(f"the settings repo has no branch {BRANCH}: rename the branch it has to {BRANCH}")
        except BaseException:
            shutil.rmtree(self.path, ignore_errors=True)
            raise

    def pull(self, mac: str) -> None:
        """Get what GitHub has. What the user did in the clone is kept, or is an error that names it, before anything
        changes. A commit that wasn't pushed yet is put on top of what GitHub has.

        Everything in this Mac's folder but its kitroll.toml is put back as git has it: a save that failed left it, and
        kitroll writes it again."""
        folder = _inside(mac)
        self._stop_at_other_work(folder)
        # Once there was a main, it has to be there: this fails if the repo was emptied, and it isn't filled with its
        # old history again
        self._online("fetch", "--quiet", "origin", *([BRANCH] if self._id(UPSTREAM) else []))
        github, base = self._id(UPSTREAM), self._base()
        if self._id("HEAD"):
            not_pushed = self._names("diff", "--name-only", "--no-renames", base or self._empty_tree(), "HEAD")
            self._stop_at(folder, not_pushed)

        mac_file = f"{folder}/{MAC_FILE}"
        here = self._hash(mac_file)
        before, theirs = (commit and self._id(f"{commit}:{mac_file}") for commit in (base, github))
        if here != before and theirs != before and here != theirs:
            raise self._changed_twice([mac_file])

        self._put_back(folder)
        if github != base:
            self._go_on_from_github(mac, base)
        self._unstage(folder)
        self._stop_at_links(folder)

    def commit(self, mac: str, message: str) -> bool:
        """Commit this Mac's folder, unless gitleaks finds a secret in what changed. Returns whether there was anything
        to commit. If it fails, the folder is again as git has it, but for what the user wrote in kitroll.toml."""
        folder = _inside(mac)
        self._stop_at_other_work(folder)
        try:
            # --force: also what a .gitignore names
            self._git("add", "--force", "--all", "--", _literal(folder))
            if not self._git("diff", "--cached", "--name-only"):
                return False
            self._stop_at_secrets()
            self._git("commit", "--quiet", "--file=-", input=message.encode(), env=_signed_by(mac))
        except BaseException:
            self.put_back(mac)
            raise
        return True

    def put_back(self, mac: str) -> None:
        """Make this Mac's folder again what git has, but for what the user wrote in kitroll.toml."""
        folder = _inside(mac)
        self._put_back(folder)
        self._unstage(folder)

    def edited(self, mac: str) -> bool:
        """Whether the user changed this Mac's kitroll.toml and it isn't committed yet."""
        mac_file = f"{_inside(mac)}/{MAC_FILE}"
        return self._hash(mac_file) != self._id(f"HEAD:{mac_file}")

    def last_commit(self) -> str | None:
        """The ID of the last commit here, pushed or not. None if there is none. Doesn't use the network."""
        return self._id("HEAD")

    def push(self, mac: str) -> None:
        """Push what is committed, also by an earlier save, after checking that the repo is private. If there is nothing
        to push, it doesn't use the network. If another Mac pushed in between, it pulls, and tries again."""
        for _ in range(PUSHES):
            github = self._id(UPSTREAM)
            if self._id("HEAD") == github:
                return
            # The URLs git really pushes to, which the user's git settings can change
            urls = self._online("remote", "get-url", "--push", "--all", "origin").stdout
            self._check_private(os.fsdecode(urls).splitlines())
            pushed = self._online("push", "--quiet", "origin", f"HEAD:refs/heads/{BRANCH}", check=False)
            if pushed.returncode == 0:
                return
            self.pull(mac)
            if self._id(UPSTREAM) == github:
                break  # nobody pushed in between: it failed for another reason
        raise CommandFailed("git push", f"exit {pushed.returncode}", pushed.stderr)

    def is_pushed(self) -> bool:
        """Whether GitHub had everything that is committed here, at the last fetch or push. Doesn't use the network."""
        return self._run_git(["merge-base", "--is-ancestor", "HEAD", UPSTREAM], check=False).returncode == 0

    def last_saved(self, mac: str) -> datetime | None:
        """When kitroll last saved this Mac's folder, of what GitHub had at the last fetch or push. None if it never
        did. Doesn't use the network. A change somebody made by hand is no save."""
        if not self._id(UPSTREAM):
            return None
        folder = _literal(_inside(mac))
        when = self._git("log", "--max-count=1", f"--author=<{EMAIL}>", "--format=%aI", UPSTREAM, "--", folder)
        return datetime.fromisoformat(when.strip()) if when else None

    def _stop_at_other_work(self, folder: str) -> None:
        """An error if the clone isn't on main, or if something outside this Mac's folder changed and isn't committed:
        that is the user's own work."""
        head = self._run_git(["symbolic-ref", "--quiet", "HEAD"], check=False).stdout
        if head != f"refs/heads/{BRANCH}\n".encode():
            raise KitrollError(
                f"{self.path} isn't on its branch {BRANCH}. kitroll uses no other: finish what was started there (git "
                f"status says what), and run git switch {BRANCH}"
            )
        changed = self._names("status", "--porcelain", "--untracked-files=all", "--no-renames")
        self._stop_at(folder, [name[3:] for name in changed])  # after two letters that say how, and a space

    def _stop_at(self, folder: str, changed: Iterable[str]) -> None:
        """An error that names those of the changed files that are outside this Mac's folder."""
        others = [name for name in changed if not name.startswith(f"{folder}/")]
        if others:
            raise KitrollError(
                f"{self.path} has changes that aren't kitroll's, outside {folder}. Commit and push them, or undo "
                f"them:{_listed(others)}"
            )

    def _stop_at_links(self, folder: str) -> None:
        """An error if a folder in this Mac's folder is a link: a save would write where it leads, such as to another
        Mac's folder."""
        for path in sorted((self.path / folder).rglob("*")):
            if path.is_symlink() and path.is_dir():
                raise KitrollError(
                    f"{path}: kitroll doesn't take this folder: it is a link. Remove it from the settings repo"
                )

    def _stop_at_secrets(self) -> None:
        """An error if gitleaks finds a secret in what is staged."""
        scan = ["gitleaks", "git", "--staged", "--redact", "--no-banner", "--log-level=error", f"--exit-code={LEAKS}"]
        try:
            done = self._runner.run(
                [*scan, "--report-format=json", "--report-path=-", "."],
                env={**OWN_SETTINGS, **NO_OWN_RULES, **self._here},
                cwd=self.path,
                check=False,
            )
        except NotInstalled:
            raise KitrollError(
                "gitleaks isn't installed. kitroll saves nothing that it can't check for secrets: install it with "
                "brew install gitleaks"
            ) from None
        if done.returncode == LEAKS:
            raise SecretFound(sorted({leak["Fingerprint"] for leak in json.loads(done.stdout)}))
        # When git fails, gitleaks says so, finds nothing and still ends with 0
        if done.returncode or done.stderr:
            raise CommandFailed("gitleaks", f"exit {done.returncode}", done.stderr)

    def _check_private(self, urls: Iterable[str]) -> None:
        for url in urls:
            problem = self._why_not_private(url)
            if problem:
                raise KitrollError(problem)

    def _base(self) -> str | None:
        """The last commit that both main here and GitHub's had. What came after it here wasn't pushed yet.

        --fork-point also finds it when somebody rewrote GitHub's history, such as to take a secret out. Without that,
        the old commits would look like new ones, and be pushed again."""
        if not self._id("HEAD") or not self._id(UPSTREAM):
            return None
        for options in (["--fork-point"], []):
            found = self._run_git(["merge-base", *options, UPSTREAM, "HEAD"], check=False).stdout
            if found:
                return found.decode().strip()
        return None

    def _put_back(self, folder: str) -> None:
        """Make this Mac's folder what git has, but for what the user wrote in kitroll.toml. That is staged, so that git
        takes it for its own: a git clean that is told to leave one file can still delete it."""
        mac_file = f"{folder}/{MAC_FILE}"
        self._unstage(folder)
        if self._hash(mac_file) != self._id(f"HEAD:{mac_file}"):
            self._git("add", "--force", "--all", "--", _literal(mac_file))
        self._git("clean", "--quiet", "-ffdx", "--", _literal(folder))
        # Only this folder: the user can have changed something else in the clone since kitroll looked
        names = self._git("ls-files", "-z", "--", _literal(folder))
        self._git("checkout-index", "--quiet", "--force", "-z", "--stdin", input=os.fsencode(names))

    def _unstage(self, folder: str) -> None:
        self._git("reset", "--quiet", "--", _literal(folder))

    def _go_on_from_github(self, mac: str, base: str | None) -> None:
        """Make main what GitHub has, with what wasn't pushed yet, after base, on top."""
        if not self._id("HEAD"):  # the repo was empty until now
            self._unstage(_inside(mac))  # else this deletes a kitroll.toml that GitHub doesn't have
            self._git("reset", "--quiet", "--hard", UPSTREAM)
            return
        try:
            # --autostash: the user's kitroll.toml, if it isn't committed
            rebase = ("rebase", "--quiet", "--autostash", "--onto", UPSTREAM, base or "--root")
            self._git(*rebase, env=_signed_by(mac))
        except BaseException as e:
            conflicts = self._names("diff", "--name-only", "--diff-filter=U")
            self._run_git(["rebase", "--abort"], check=False)
            if conflicts and isinstance(e, CommandFailed):
                raise self._changed_twice(conflicts) from None
            raise

    def _changed_twice(self, names: Iterable[str]) -> KitrollError:
        return KitrollError(
            f"changed both on this Mac and on GitHub:{_listed(names)}\nkitroll doesn't choose. Put what you want to "
            f"keep in the one here, in {self.path}, undo the change on GitHub, and run this again"
        )

    def _id(self, name: str) -> str | None:
        """git's ID of a commit or a file, such as HEAD or HEAD:README.md. None if there is no such thing."""
        found = self._run_git(["rev-parse", "--verify", "--quiet", name], check=False).stdout
        return found.decode().strip() or None

    def _hash(self, name: str) -> str | None:
        """The ID git would give the file as it is now, or None if it isn't there."""
        if not (self.path / name).is_file():
            return None
        return self._git("hash-object", "--", name).strip()

    def _empty_tree(self) -> str:
        """The ID of a folder with nothing in it: what everything is new compared to."""
        return self._git("hash-object", "-t", "tree", "--stdin").strip()

    def _names(self, command: str, *arguments: str) -> list[str]:
        """What a git command that lists files prints, whatever characters are in their names."""
        return [name for name in self._git(command, "-z", *arguments).split("\0") if name]

    def _git(self, *arguments: str, input: bytes = b"", env: Mapping[str, str] | None = None) -> str:
        """What a git command prints, one that needs nothing but the clone."""
        return os.fsdecode(self._run_git(arguments, input=input, env=env).stdout)

    def _run_git(
        self, arguments: Iterable[str], *, input: bytes = b"", env: Mapping[str, str] | None = None, check: bool = True
    ) -> Completed:
        env = {**OWN_SETTINGS, **self._here, **(env or {})}
        return self._runner.run(["git", *arguments], input=input, env=env, cwd=self.path, check=check)

    def _online(self, *arguments: str, cwd: Path | None = None, check: bool = True) -> Completed:
        """Run a git command that needs the user's git settings: where the repo is, and how to sign in. Without cwd, it
        runs in the clone."""
        env = ASK_NOTHING if cwd else {**ASK_NOTHING, **self._here}
        return self._runner.run(
            ["git", *arguments], env=env, cwd=cwd or self.path, timeout=NETWORK_SECONDS, check=check
        )


def _inside(mac: str) -> str:
    """The Mac's folder, as git names it. Any other name would be another folder than one Mac's, and pull empties it."""
    if mac in ("", ".", "..") or "/" in mac:
        raise KitrollError(f"a Mac can't be called {mac!r}: its name is the name of its folder")
    return f"{MACHINES}/{mac}"


def _literal(name: str) -> str:
    """A path for a git command that would take * and the like as a pattern."""
    return f":(literal){name}"


def _signed_by(mac: str) -> dict[str, str]:
    """The history says which Mac it was, not who. The user's own name and email aren't needed, and GitHub can refuse a
    push that shows a private email."""
    who = {"NAME": mac, "EMAIL": EMAIL}
    return {f"GIT_{role}_{key}": value for role in ("AUTHOR", "COMMITTER") for key, value in who.items()}


def _listed(names: Iterable[str]) -> str:
    return "".join(f"\n  {name}" for name in names)
