"""The settings repo with real git: GitHub is a bare repo on this disk, and each Mac a clone of it. gitleaks is a fake,
but in one test."""

import json
import os
import shutil
import subprocess
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path

import pytest

from kitroll.errors import KitrollError
from kitroll.runner import CommandFailed, Completed, NotInstalled, SubprocessRunner
from kitroll.settings_repo import LEAKS, NETWORK_SECONDS, PUSHES, SettingsRepo

URL = "https://example.com/you/my-macs.git"
SECRET = "made-up-5ecret"  # what the fake gitleaks looks for

Logged = Callable[[], str]


class Programs:
    """Runs git for real, and a fake gitleaks. That one looks at what the real one does: what git diff says is staged,
    in the same folder and environment."""

    def __init__(self) -> None:
        self.gitleaks: Completed | None = None  # what it answers, whatever is staged
        self.gitleaks_installed = True
        self.before_push: Callable[[], object] = lambda: None
        self.ran: list[tuple[list[str], Mapping[str, str], float | None]] = []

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
        self.ran.append((list(args), env or {}, timeout))
        if args[0] == "gitleaks":
            return self._gitleaks(env, cwd)
        if args[1] == "push":
            self.before_push()
        return SubprocessRunner().run(args, input=input, env=env, cwd=cwd, timeout=timeout, check=check)

    def _gitleaks(self, env: Mapping[str, str] | None, cwd: Path | None) -> Completed:
        if not self.gitleaks_installed:
            raise NotInstalled("gitleaks isn't installed, or isn't on the PATH")
        if self.gitleaks:
            return self.gitleaks
        diff = SubprocessRunner().run(["git", "diff", "-U0", "--no-ext-diff", "--staged", "."], env=env, cwd=cwd)
        found, file = [], ""
        for line in diff.stdout.decode().splitlines():
            if line.startswith("+++ b/"):
                file = line.removeprefix("+++ b/")
            elif line.startswith("+") and SECRET in line:
                found.append({"Fingerprint": f"{file}:made-up-rule:1", "Secret": SECRET})
        return Completed(LEAKS if found else 0, json.dumps(found).encode(), "")

    def commands(self) -> list[str]:
        return [args[1] for args, _, _ in self.ran if args[0] == "git"]


class Mac:
    """A Mac with a clone of the settings repo."""

    def __init__(self, home: Path, *, check: Callable[[str], str | None] = lambda _: None) -> None:
        self.name = home.name
        self.programs = Programs()
        self.repo = SettingsRepo(home / "repo", self.programs, check)
        self.repo.clone(URL)

    def put(self, name: str, text: str | None) -> None:
        """Write a file in this Mac's folder, or delete it."""
        path = self.repo.folder(self.name) / name
        if text is None:
            path.unlink()
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode())

    def files(self) -> dict[str, str]:
        """This Mac's folder."""
        folder = self.repo.folder(self.name)
        return {str(path.relative_to(folder)): path.read_text() for path in folder.rglob("*") if path.is_file()}

    def save(self, **files: str) -> None:
        """Save these files, named without their .toml."""
        self.repo.pull(self.name)
        for name, text in files.items():
            self.put(f"{name}.toml", text)
        assert self.repo.commit(self.name, f"{self.name}: {', '.join(files)}")
        self.repo.push(self.name)

    def git(self, *arguments: str) -> str:
        return git(self.repo.path, *arguments)

    def state(self) -> tuple[str, str, str, dict[str, str]]:
        """Everything a pull could change here, but what it knows of GitHub."""
        return self.git("rev-parse", "HEAD"), self.git("status", "--short"), self.git("stash", "list"), self.files()


def git(folder: Path, *arguments: str) -> str:
    """Run git as somebody who works there by hand."""
    env = {name: value for name, value in os.environ.items() if not name.startswith(("GIT_", "XDG_"))}
    env |= {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
    env |= {f"GIT_{role}_{key}": "somebody" for role in ("AUTHOR", "COMMITTER") for key in ("NAME", "EMAIL")}
    done = subprocess.run(
        ["git", "-C", str(folder), "-c", "core.hooksPath=/dev/null", *arguments],
        check=True,
        capture_output=True,
        env=env,
    )
    return done.stdout.decode().rstrip("\n")


@pytest.fixture
def github(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An empty settings repo. git reaches it at URL, with settings a user could have that would get in kitroll's way:
    no name or email, commits signed, line endings changed, kitroll's files ignored, colors in every output, another
    name for origin, and hooks that refuse everything. And kitroll runs as if from a git hook."""
    theirs = tmp_path / "theirs"
    hooks = theirs / "template/hooks"
    hooks.mkdir(parents=True)
    for hook in ("pre-commit", "commit-msg", "pre-push", "pre-rebase"):
        (hooks / hook).write_text("#!/bin/sh\nexit 1\n")
        (hooks / hook).chmod(0o755)
    (theirs / "git").mkdir()
    (theirs / "git/ignore").write_text("*.toml\nfiles/\n")
    (theirs / "git/attributes").write_text("*.toml -diff\n")
    bare = tmp_path / "github.git"
    (theirs / "config").write_text(
        f'[url "{bare}"]\n\tinsteadOf = {URL}\n[init]\n\ttemplateDir = {theirs / "template"}\n'
        "[core]\n\tautocrlf = true\n[commit]\n\tgpgSign = true\n[gpg]\n\tprogram = no-such-program\n"
        "[user]\n\tuseConfigOnly = true\n[color]\n\tui = always\n[clone]\n\tdefaultRemoteName = elsewhere\n"
    )
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(name)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(theirs / "config"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(theirs))
    monkeypatch.setenv("GIT_DIR", str(tmp_path / "elsewhere"))
    monkeypatch.setenv("GIT_INDEX_FILE", str(tmp_path / "elsewhere/index"))
    git(tmp_path, "init", "--quiet", "--bare", "--initial-branch=trunk", str(bare))
    return bare


@pytest.fixture
def desktop(github: Path, tmp_path: Path) -> Mac:
    """The first Mac, with something saved."""
    mac = Mac(tmp_path / "desktop")
    mac.save(kitroll="mine", settings="a = 1\n")
    return mac


@pytest.fixture
def laptop(desktop: Mac, tmp_path: Path) -> Mac:
    """A second one."""
    mac = Mac(tmp_path / "laptop")
    mac.save(kitroll="mine", settings="b = 1\n")
    return mac


def on_github(github: Path, name: str) -> str:
    return git(github, "show", f"main:{name}")


def subjects(github: Path) -> list[str]:
    """What was committed on GitHub, the last one first."""
    return git(github, "log", "--format=%s", "main").splitlines()


def edit_on_github(tmp_path: Path, name: str, text: str) -> None:
    """Change a file as somebody does on GitHub's website."""
    folder = tmp_path / "website"
    git(tmp_path, "clone", "--quiet", "--branch=main", str(tmp_path / "github.git"), str(folder))
    (folder / name).parent.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(text)
    git(folder, "add", "--all")
    git(folder, "commit", "--quiet", f"--message=Edit {Path(name).name}")
    git(folder, "push", "--quiet")
    shutil.rmtree(folder)


# clone


def test_the_first_commit_of_an_empty_repo_goes_to_main(github: Path, tmp_path: Path) -> None:
    mac = Mac(tmp_path / "desktop")
    assert mac.repo.macs() == []
    mac.repo.pull("desktop")
    mac.put("kitroll.toml", "mine\r\n")
    mac.put("files/.zprofile", "one\r\ntwo\n")
    assert mac.repo.commit("desktop", "desktop: 1 file\n\nfile .zprofile")
    mac.repo.push("desktop")
    assert git(github, "branch", "--format=%(refname)") == "refs/heads/main"
    assert git(github, "log", "--format=%an <%ae>, %cn <%ce>%n%B", "main") == (
        "desktop <kitroll@localhost>, desktop <kitroll@localhost>\ndesktop: 1 file\n\nfile .zprofile"
    )
    # Byte for byte, whatever the user's git does to line endings
    assert git(github, "cat-file", "-s", "main:machines/desktop/files/.zprofile") == "9"
    assert mac.git("status", "--short", "--ignored") == ""
    assert mac.repo.macs() == ["desktop"]


def test_a_clone_has_the_macs_that_were_saved(laptop: Mac, tmp_path: Path) -> None:
    edit_on_github(tmp_path, "machines/not-a-mac/README.md", "no kitroll.toml")
    edit_on_github(tmp_path, "machines/README.md", "no folder")
    third = Mac(tmp_path / "third")
    assert third.repo.macs() == ["desktop", "laptop"]
    assert (third.repo.folder("desktop") / "settings.toml").read_bytes() == b"a = 1\n"


def test_only_a_private_repo_is_cloned(github: Path, tmp_path: Path) -> None:
    asked = []

    def public(url: str) -> str:
        asked.append(url)
        return "it is public"

    with pytest.raises(KitrollError, match="^it is public$"):
        Mac(tmp_path / "desktop", check=public)
    assert asked == [str(github)]  # where git really goes, by the user's settings
    assert not (tmp_path / "desktop/repo").exists()


@pytest.mark.parametrize(
    ("url", "problem"), [(f"https://{SECRET}@example.com/m", "token in it"), ("/srv/my-macs.git", "HTTPS or SSH")]
)
def test_a_url_kitroll_doesnt_take_isnt_cloned(url: str, problem: str, tmp_path: Path) -> None:
    programs = Programs()
    with pytest.raises(KitrollError, match=problem) as error:
        SettingsRepo(tmp_path / "repo", programs, lambda _: None).clone(url)
    assert SECRET not in str(error.value) and not programs.ran


def test_a_clone_that_fails_leaves_nothing_behind(github: Path, tmp_path: Path) -> None:
    git(tmp_path, "clone", "--quiet", str(github), str(tmp_path / "other"))
    git(tmp_path / "other", "commit", "--quiet", "--allow-empty", "--message=x")
    git(tmp_path / "other", "push", "--quiet", "origin", "HEAD:trunk")
    with pytest.raises(KitrollError, match="the settings repo has no branch main: rename"):
        Mac(tmp_path / "desktop")
    assert not (tmp_path / "desktop/repo").exists()
    github.rename(tmp_path / "gone")
    with pytest.raises(CommandFailed, match="git clone .* failed"):
        Mac(tmp_path / "desktop")
    assert not (tmp_path / "desktop/repo").exists()


def test_a_folder_that_is_there_already_is_left_alone(desktop: Mac) -> None:
    desktop.put("kitroll.toml", "edited")
    with pytest.raises(KitrollError, match="is there already"):
        desktop.repo.clone(URL)
    assert desktop.files()["kitroll.toml"] == "edited"


def test_a_clone_knows_the_url_it_was_made_with(desktop: Mac) -> None:
    assert desktop.repo.url() == URL  # and not where the user's settings send git instead


# pull


def test_a_pull_gets_what_another_mac_saved(desktop: Mac, laptop: Mac) -> None:
    before = desktop.files()
    desktop.repo.pull("desktop")
    assert desktop.repo.macs() == ["desktop", "laptop"]
    assert desktop.files() == before
    assert desktop.git("status", "--short") == ""


@pytest.mark.parametrize("committed", [False, True])
def test_a_pull_keeps_an_edit_to_kitroll_toml(committed: bool, github: Path, desktop: Mac, laptop: Mac) -> None:
    desktop.put("kitroll.toml", "edited")
    if committed:
        desktop.git("commit", "--quiet", "--all", "--message=Edit it here")
    laptop.save(settings="b = 2\n")
    desktop.repo.pull("desktop")
    assert desktop.files() == {"kitroll.toml": "edited", "settings.toml": "a = 1\n"}
    assert (desktop.repo.folder("laptop") / "settings.toml").read_text() == "b = 2\n"
    assert desktop.git("status", "--short") == ("" if committed else " M machines/desktop/kitroll.toml")
    assert desktop.repo.commit("desktop", "desktop: kitroll.toml") is not committed
    desktop.repo.push("desktop")
    assert on_github(github, "machines/desktop/kitroll.toml") == "edited"
    # It is still the user's own commit
    assert ("somebody" in git(github, "log", "--max-count=1", "--format=%an", "main")) is committed


def test_a_pull_keeps_a_kitroll_toml_that_was_never_committed(github: Path, tmp_path: Path) -> None:
    """As after a first save that found a secret. The pull is the first to get anything from the repo, or not."""
    early, first = Mac(tmp_path / "early"), Mac(tmp_path / "first")
    for _ in range(2):
        first.save(settings=f"{len(first.programs.ran)}")
        early.put("kitroll.toml", "mine")
        early.put("settings.toml", "left over")
        early.repo.pull("early")
        assert early.files() == {"kitroll.toml": "mine"}
        assert (early.repo.folder("first") / "settings.toml").read_text() == first.files()["settings.toml"]
        assert early.git("status", "--short") == "?? machines/early/"


@pytest.mark.parametrize("committed", [False, True])
def test_kitroll_toml_changed_here_and_on_github_stops_a_pull(
    committed: bool, desktop: Mac, laptop: Mac, tmp_path: Path
) -> None:
    desktop.put("kitroll.toml", "edited here")
    if committed:
        desktop.git("commit", "--quiet", "--all", "--message=Edit it here")
    desktop.put("settings.toml", "left over")
    edit_on_github(tmp_path, "machines/desktop/kitroll.toml", "edited there")
    before = desktop.state()
    with pytest.raises(KitrollError, match=r"changed both on this Mac and on GitHub:\n  machines/desktop/kitroll.toml"):
        desktop.repo.pull("desktop")
    assert desktop.state() == before
    # What the error says to do works
    edit_on_github(tmp_path, "machines/desktop/kitroll.toml", "mine")
    desktop.repo.pull("desktop")
    assert desktop.files() == {"kitroll.toml": "edited here", "settings.toml": "a = 1\n"}


def test_the_same_edit_here_and_on_github_is_no_conflict(desktop: Mac, tmp_path: Path) -> None:
    desktop.put("kitroll.toml", "edited")
    edit_on_github(tmp_path, "machines/desktop/kitroll.toml", "edited")
    desktop.repo.pull("desktop")
    assert desktop.files()["kitroll.toml"] == "edited"
    assert desktop.git("status", "--short") == ""


def test_an_edit_on_github_alone_is_pulled(desktop: Mac, tmp_path: Path) -> None:
    edit_on_github(tmp_path, "machines/desktop/kitroll.toml", "edited there")
    desktop.repo.pull("desktop")
    assert desktop.files()["kitroll.toml"] == "edited there"


@pytest.mark.parametrize("staged", [False, True])
def test_what_a_failed_save_left_is_put_back(staged: bool, desktop: Mac) -> None:
    desktop.save(more="1", other="1")
    before = desktop.files()
    desktop.put("settings.toml", "left over")
    desktop.put("other.toml", None)
    desktop.put("more.toml", None)
    desktop.put("more.toml/new", "left over")
    desktop.put("files/.DS_Store", "left over")
    if staged:
        desktop.git("add", "--force", "--all")
    desktop.repo.pull("desktop")
    assert desktop.files() == before
    assert desktop.git("status", "--short", "--ignored") == ""


@pytest.mark.parametrize("name", ["machines/laptop/settings.toml", "machines/desktop-2/new.toml", "é new.md"])
@pytest.mark.parametrize("committed", [False, True])
def test_a_change_elsewhere_in_the_clone_is_named_and_left_alone(
    name: str, committed: bool, desktop: Mac, laptop: Mac
) -> None:
    desktop.repo.pull("desktop")
    desktop.put(f"../../{name}", "the user's own work")
    if committed:
        desktop.git("add", "--all")
        desktop.git("commit", "--quiet", "--message=Mine")
    desktop.put("settings.toml", "left over")
    before = desktop.state()
    with pytest.raises(KitrollError, match=f"outside machines/desktop.*:\n  {name}$"):
        desktop.repo.pull("desktop")
    if not committed:
        with pytest.raises(KitrollError, match=f"\n  {name}$"):
            desktop.repo.commit("desktop", "desktop: 1 setting")
    assert desktop.state() == before
    assert (desktop.repo.path / name).read_text() == "the user's own work"


def test_what_finder_leaves_in_the_clone_is_nobodys_work(desktop: Mac) -> None:
    (desktop.repo.path / ".DS_Store").touch()
    desktop.repo.pull("desktop")


@pytest.mark.parametrize("name", ["files", "data/com.example.editor"])
def test_a_folder_that_is_a_link_stops_a_pull(name: str, desktop: Mac, laptop: Mac) -> None:
    """A save would write to the other Mac's folder."""
    link = laptop.repo.folder("laptop") / name
    link.parent.mkdir(exist_ok=True)
    link.symlink_to(laptop.repo.folder("desktop"))
    laptop.git("add", "--all")
    laptop.git("commit", "--quiet", "--message=Share it")
    with pytest.raises(KitrollError, match=f"machines/laptop/{name}: .* it is a link"):
        laptop.repo.pull("laptop")
    # What the error says to do works
    laptop.git("rm", "--quiet", f"machines/laptop/{name}")
    laptop.git("commit", "--quiet", "--message=Don't")
    laptop.repo.pull("laptop")


def test_a_clone_on_another_branch_is_left_alone(desktop: Mac) -> None:
    desktop.git("switch", "--quiet", "--create", "mine")
    desktop.put("settings.toml", "a = 2\n")
    for do in (lambda: desktop.repo.pull("desktop"), lambda: desktop.repo.commit("desktop", "desktop: 1 setting")):
        with pytest.raises(KitrollError, match="isn't on its branch main.*git switch main"):
            do()
    assert desktop.files()["settings.toml"] == "a = 2\n"


def test_a_commit_that_doesnt_fit_with_github_is_named_and_kept(desktop: Mac, tmp_path: Path) -> None:
    """Only somebody who edits what kitroll writes gets here."""
    desktop.put("settings.toml", "a = 2\n")
    assert desktop.repo.commit("desktop", "desktop: 1 setting")
    edit_on_github(tmp_path, "machines/desktop/settings.toml", "a = 3\n")
    desktop.put("kitroll.toml", "edited")
    before = desktop.state()
    with pytest.raises(KitrollError, match=r"changed both on this Mac and on GitHub:\n  machines/desktop/settings.tom"):
        desktop.repo.pull("desktop")
    assert desktop.state() == before


def test_a_commit_that_cant_be_put_on_top_of_githubs_is_kept(desktop: Mac, laptop: Mac, github: Path) -> None:
    """The clone's own settings count, also those somebody made there. Here git stops halfway, and nothing conflicts."""
    desktop.put("settings.toml", "a = 2\n")
    assert desktop.repo.commit("desktop", "desktop: 1 setting")
    desktop.put("kitroll.toml", "edited")
    desktop.git("config", "commit.gpgSign", "true")
    desktop.git("config", "gpg.program", "no-such-program")
    before = desktop.state()
    with pytest.raises(CommandFailed, match="^git rebase .* failed") as error:
        desktop.repo.pull("desktop")
    assert "failed to write commit object" in error.value.unlogged
    assert desktop.state() == before
    assert desktop.git("symbolic-ref", "HEAD") == "refs/heads/main"
    # It goes on once the reason is gone
    desktop.git("config", "commit.gpgSign", "false")
    desktop.repo.pull("desktop")
    desktop.repo.push("desktop")
    assert subjects(github)[:2] == ["desktop: 1 setting", "laptop: kitroll, settings"]
    assert desktop.files() == {"kitroll.toml": "edited", "settings.toml": "a = 2\n"}


def test_what_was_taken_out_of_githubs_history_isnt_pushed_again(github: Path, desktop: Mac, tmp_path: Path) -> None:
    kept = git(github, "rev-parse", "main")
    desktop.save(settings="to be forgotten")
    desktop.put("more.toml", "not pushed yet")
    desktop.repo.commit("desktop", "desktop: more")
    git(github, "update-ref", "refs/heads/main", kept)
    desktop.repo.pull("desktop")
    desktop.repo.push("desktop")
    assert subjects(github) == ["desktop: more", "desktop: kitroll, settings"]


def test_a_repo_that_was_emptied_isnt_filled_again(github: Path, desktop: Mac) -> None:
    git(github, "update-ref", "-d", "refs/heads/main")
    for _ in range(2):
        with pytest.raises(CommandFailed, match="git fetch"):
            desktop.repo.pull("desktop")


def test_a_clone_without_its_git_folder_doesnt_change_the_repo_around_it(desktop: Mac, tmp_path: Path) -> None:
    """The home folder can be a git repo of its own."""
    git(tmp_path, "init", "--quiet")
    shutil.rmtree(desktop.repo.path / ".git")
    for do in (lambda: desktop.repo.pull("desktop"), lambda: desktop.repo.commit("desktop", "x")):
        with pytest.raises(KitrollError):
            do()
    assert "mine" in desktop.files()["kitroll.toml"]
    assert git(tmp_path, "diff", "--cached", "--name-only") == ""


@pytest.mark.parametrize("name", ["", ".", "..", "a/b", "../desktop"])
def test_a_name_that_isnt_one_folder_is_refused(name: str, desktop: Mac) -> None:
    for do in (desktop.repo.pull, desktop.repo.folder, lambda mac: desktop.repo.commit(mac, "x")):
        with pytest.raises(KitrollError, match="can't be called"):
            do(name)


def test_a_name_with_a_pattern_in_it_means_only_itself(desktop: Mac, tmp_path: Path) -> None:
    odd = Mac(tmp_path / "[d]*")
    assert odd.repo.last_saved(odd.name) is None
    odd.save(kitroll="mine")
    odd.put("kitroll.toml", "edited")
    odd.put("left-over", "")
    odd.repo.pull(odd.name)
    assert odd.files() == {"kitroll.toml": "edited"}
    assert (odd.repo.folder("desktop") / "settings.toml").exists()


# commit


def test_what_the_repo_tells_git_about_files_doesnt_change_what_is_saved(desktop: Mac, tmp_path: Path) -> None:
    """GitHub offers a .gitignore for a new repo, and its app adds a .gitattributes that changes line endings."""
    edit_on_github(tmp_path, ".gitignore", "*.log\nfiles/\n")
    edit_on_github(tmp_path, ".gitattributes", "* text=auto\n")
    desktop.repo.pull("desktop")
    desktop.put("files/.zprofile", "one\r\ntwo\r\n")
    assert desktop.repo.commit("desktop", "desktop: 1 file")
    assert desktop.git("cat-file", "-s", "HEAD:machines/desktop/files/.zprofile") == "10"


@pytest.mark.parametrize("rule", ["ident", "working-tree-encoding=UTF-16", "text eol=crlf", "filter=lfs -diff"])
def test_a_saved_gitattributes_doesnt_change_the_files_next_to_it(rule: str, desktop: Mac, tmp_path: Path) -> None:
    """A user can keep the .gitattributes of their home folder, which then counts for files/ in the clone."""
    text = "$Id$ and $Id: mine $\none\ntwo\r\n"
    desktop.put("files/.gitattributes", f"* {rule}\n")
    desktop.put("files/notes", text)
    assert desktop.repo.commit("desktop", "desktop: 2 files")
    desktop.repo.push("desktop")
    other = Mac(tmp_path / "other")
    assert (other.repo.folder("desktop") / "files/notes").read_bytes() == text.encode()
    desktop.put("files/notes", f"{text}{SECRET}")
    with pytest.raises(KitrollError, match="files/notes:made-up-rule"):
        desktop.repo.commit("desktop", "desktop: 1 file")
    assert (desktop.repo.folder("desktop") / "files/notes").read_bytes() == text.encode()


def test_only_a_change_is_committed(desktop: Mac) -> None:
    desktop.programs.ran.clear()
    assert not desktop.repo.commit("desktop", "desktop: nothing")
    assert "commit" not in desktop.programs.commands()
    desktop.put("settings.toml", None)
    assert desktop.repo.commit("desktop", "desktop: 1 setting")
    assert (
        desktop.git("show", "--format=%s", "--name-status") == "desktop: 1 setting\n\nD\tmachines/desktop/settings.toml"
    )


@pytest.mark.parametrize("before", ["", "a\0"])
def test_a_secret_is_named_by_its_place_and_never_committed(
    before: str, github: Path, tmp_path: Path, logged: Logged
) -> None:
    mac = Mac(tmp_path / "desktop")
    for saved in (False, True):
        if saved:
            mac.save(kitroll="mine", settings="a = 1\n")
        mac.put("kitroll.toml", "edited")
        mac.put("files/.zprofile", f"{before}export TOKEN={SECRET}")
        with pytest.raises(KitrollError, match=r"\n  machines/desktop/files/.zprofile:made-up-rule:1\n") as error:
            mac.repo.commit("desktop", "desktop: 1 file")
        assert SECRET not in f"{error.value}{error.value.unlogged}{logged()}"
        assert mac.git("diff", "--cached", "--name-only") == ""
        # The folder is as it was, but for what the user wrote
        assert mac.files() == {"kitroll.toml": "edited", **({"settings.toml": "a = 1\n"} if saved else {})}
    assert subjects(github) == ["desktop: kitroll, settings"] and mac.git("rev-list", "--count", "HEAD") == "1"


def test_nothing_is_committed_without_gitleaks(desktop: Mac) -> None:
    desktop.programs.gitleaks_installed = False
    head = desktop.git("rev-parse", "HEAD")
    desktop.put("settings.toml", "a = 2\n")
    with pytest.raises(KitrollError, match="brew install gitleaks"):
        desktop.repo.commit("desktop", "desktop: 1 setting")
    assert desktop.git("rev-parse", "HEAD") == head and desktop.git("status", "--short") == ""


@pytest.mark.parametrize("committed", [False, True])
def test_a_folder_can_be_put_back(committed: bool, github: Path, tmp_path: Path) -> None:
    """As after a save that couldn't write all of it."""
    mac = Mac(tmp_path / "desktop")
    if committed:
        mac.save(kitroll="mine", settings="a = 1\n")
        assert not mac.repo.edited("desktop")
    before = mac.files()
    mac.put("kitroll.toml", "edited")
    assert mac.repo.edited("desktop")
    mac.put("settings.toml", "a = 2\n")
    mac.put("files/new", "")
    mac.repo.put_back("desktop")
    assert mac.files() == before | {"kitroll.toml": "edited"}
    assert mac.repo.edited("desktop") and mac.git("diff", "--cached", "--name-only") == ""


@pytest.mark.parametrize("answer", [Completed(1, b"", ""), Completed(0, b"[]", "[git] fatal: no")])
def test_a_scan_that_fails_doesnt_count_as_clean(answer: Completed, desktop: Mac) -> None:
    """gitleaks also ends with 0 when it couldn't read anything."""
    desktop.programs.gitleaks = answer
    desktop.put("settings.toml", "a = 2\n")
    with pytest.raises(CommandFailed, match="^gitleaks failed") as error:
        desktop.repo.commit("desktop", "desktop: 1 setting")
    assert answer.stderr in error.value.unlogged
    assert desktop.git("status", "--short") == ""


def test_the_users_own_gitleaks_config_isnt_used(desktop: Mac) -> None:
    desktop.put("settings.toml", "a = 2\n")
    assert desktop.repo.commit("desktop", "desktop: 1 setting")
    env = [env for args, env, _ in desktop.programs.ran if args[0] == "gitleaks"][-1]
    assert env["GITLEAKS_CONFIG"] == env["GITLEAKS_CONFIG_TOML"] == ""  # gitleaks takes that for not set


@pytest.mark.skipif(not shutil.which("gitleaks"), reason="gitleaks isn't installed")
def test_the_real_gitleaks_finds_a_secret_in_every_kind_of_file(
    desktop: Mac, logged: Logged, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Real(Programs):
        def _gitleaks(self, env: Mapping[str, str] | None, cwd: Path | None) -> Completed:
            return SubprocessRunner().run(self.ran[-1][0], env=env, cwd=cwd, check=False)

    # A config for the user's own projects, with which it would find nothing here
    rules = "[[rules]]\nid = 'mine'\nregex = 'nothing-like-it'\n"
    (tmp_path / "mine.toml").write_text(rules)
    monkeypatch.setenv("GITLEAKS_CONFIG", str(tmp_path / "mine.toml"))
    monkeypatch.setenv("GITLEAKS_CONFIG_TOML", rules)
    repo = SettingsRepo(desktop.repo.path, Real(), lambda _: None)
    desktop.put("settings.toml", "a = 2\n")
    assert repo.commit("desktop", "desktop: 1 setting")
    # Made here, so that this file has nothing that a scan of kitroll's own repo finds
    token = "_".join(["ghp", sha256(b"made up").hexdigest()[:36]])
    names = ["files/.zprofile", "files/Library/Application Support/é/settings.json", "files/binary"]
    for name in names:
        desktop.put(name, f"{'\0' if name == names[2] else ''}first\nexport TOKEN={token}\n")
    with pytest.raises(KitrollError) as error:
        repo.commit("desktop", "desktop: 3 files")
    for name in names:
        assert f"\n  machines/desktop/{name}:github-pat:2\n" in str(error.value)
    assert token not in f"{error.value}{error.value.unlogged}{logged()}"
    # A false alarm
    lines = [line.strip() for line in str(error.value).splitlines() if ":github-pat:" in line]
    (desktop.repo.path / ".gitleaksignore").write_text("\n".join(lines))
    desktop.git("add", "--all")
    desktop.git("commit", "--quiet", "--message=No secrets")
    for name in names:
        desktop.put(name, f"{'\0' if name == names[2] else ''}first\nexport TOKEN={token}\n")
    assert repo.commit("desktop", "desktop: 3 files")


# push


def test_every_url_a_push_goes_to_has_to_be_private(github: Path, desktop: Mac, tmp_path: Path) -> None:
    asked = []

    def check(url: str) -> str | None:
        asked.append(url)
        return "two is public" if "two" in url else None

    for url in ("https://one.example/m", "https://two.example/m"):
        desktop.git("remote", "set-url", "--push", "--add", "origin", url)
    repo = SettingsRepo(desktop.repo.path, desktop.programs, check)
    desktop.put("settings.toml", "a = 2\n")
    assert repo.commit("desktop", "desktop: 1 setting")
    desktop.programs.ran.clear()
    with pytest.raises(KitrollError, match="^two is public$"):
        repo.push("desktop")
    assert asked == ["https://one.example/m", "https://two.example/m"]
    assert "push" not in desktop.programs.commands()


def test_a_push_goes_on_after_another_mac_pushed_in_between(github: Path, desktop: Mac, laptop: Mac) -> None:
    desktop.repo.pull("desktop")
    desktop.put("settings.toml", "a = 2\n")
    desktop.repo.commit("desktop", "desktop: 1 setting")
    laptop.save(settings="b = 2\n")
    desktop.repo.push("desktop")
    assert subjects(github)[:2] == ["desktop: 1 setting", "laptop: settings"]
    assert on_github(github, "machines/desktop/settings.toml") == "a = 2"
    assert on_github(github, "machines/laptop/settings.toml") == "b = 2"
    assert git(github, "rev-list", "--merges", "main") == ""
    assert git(github, "log", "--max-count=1", "--format=%an, %cn", "main") == "desktop, desktop"


def test_two_macs_can_be_the_first_in_an_empty_repo(github: Path, tmp_path: Path) -> None:
    one, two = Mac(tmp_path / "one"), Mac(tmp_path / "two")
    for mac in (one, two):
        mac.put("kitroll.toml", mac.name)
        mac.repo.commit(mac.name, f"{mac.name}: set up")
    one.repo.push("one")
    two.repo.push("two")
    assert subjects(github) == ["two: set up", "one: set up"]


def test_a_push_isnt_tried_forever_and_the_commit_stays(github: Path, desktop: Mac, laptop: Mac) -> None:
    desktop.repo.pull("desktop")
    desktop.put("settings.toml", "a = 2\n")
    desktop.repo.commit("desktop", "desktop: 1 setting")
    desktop.programs.ran.clear()
    desktop.programs.before_push = lambda: laptop.save(settings=f"b = '{len(laptop.programs.ran)}'\n")
    with pytest.raises(CommandFailed, match=r"^git push failed \(exit 1\)$") as error:
        desktop.repo.push("desktop")
    assert "rejected" in error.value.unlogged
    assert desktop.programs.commands().count("push") == PUSHES
    assert not any("force" in argument for args, _, _ in desktop.programs.ran if "push" in args for argument in args)
    assert "desktop: 1 setting" not in subjects(github)
    # It goes out with the next push, also of a save that finds nothing new
    desktop.programs.before_push = lambda: None
    desktop.repo.pull("desktop")
    assert desktop.files()["settings.toml"] == "a = 2\n"
    assert not desktop.repo.commit("desktop", "desktop: nothing")
    desktop.repo.push("desktop")
    assert subjects(github)[0] == "desktop: 1 setting"


def test_a_push_that_fails_for_another_reason_isnt_tried_again(github: Path, desktop: Mac) -> None:
    hook = github / "hooks/pre-receive"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\necho 'no room left'\nexit 1\n")
    hook.chmod(0o755)
    desktop.put("settings.toml", "a = 2\n")
    desktop.repo.commit("desktop", "desktop: 1 setting")
    desktop.programs.ran.clear()
    with pytest.raises(CommandFailed, match="^git push failed") as error:
        desktop.repo.push("desktop")
    assert "no room left" in error.value.unlogged
    assert desktop.programs.commands().count("push") == 1


def test_nothing_to_push_needs_no_network(github: Path, desktop: Mac) -> None:
    github.rename(github.with_name("gone"))
    desktop.repo.push("desktop")


def test_what_uses_the_network_has_a_time_limit_and_asks_nothing(desktop: Mac) -> None:
    for args, env, timeout in desktop.programs.ran:
        if args[1] in ("clone", "fetch", "push"):
            assert timeout == NETWORK_SECONDS
            assert (env["GIT_TERMINAL_PROMPT"], env["GCM_INTERACTIVE"], env["SSH_ASKPASS_REQUIRE"]) == (
                "0",
                "never",
                "never",
            )
    assert {"clone", "fetch", "push"} <= set(desktop.programs.commands())


def test_whether_everything_is_pushed(github: Path, desktop: Mac, laptop: Mac, tmp_path: Path) -> None:
    desktop.git("fetch", "--quiet", str(github), "main:refs/remotes/origin/main")
    assert desktop.repo.is_pushed()  # it is behind GitHub, and has nothing that isn't there
    desktop.repo.pull("desktop")
    desktop.put("settings.toml", "a = 2\n")
    desktop.repo.commit("desktop", "desktop: 1 setting")
    assert not desktop.repo.is_pushed()
    desktop.repo.push("desktop")
    assert desktop.repo.is_pushed()
    first = Mac(tmp_path / "first")
    first.git("update-ref", "-d", "refs/remotes/origin/main")
    assert not first.repo.is_pushed()


# last_saved


def test_when_a_mac_was_last_saved(github: Path, tmp_path: Path) -> None:
    mac, other = Mac(tmp_path / "desktop"), Mac(tmp_path / "laptop")
    assert mac.repo.last_saved("desktop") is None
    mac.save(settings="a = 1\n")
    when = mac.repo.last_saved("desktop")
    assert when and timedelta() <= datetime.now(UTC) - when < timedelta(minutes=5)
    assert mac.repo.last_saved("laptop") is None
    # None of these is a save of this Mac: another Mac's, an edit by hand, and one that isn't on GitHub yet
    old = "2020-01-02T03:04:05+01:00"
    git(github, "update-ref", "-d", "refs/heads/main")
    mac = Mac(tmp_path / "again/desktop")
    mac.put("settings.toml", "a = 1\n")
    mac.git("add", "--all")
    mac.git("commit", "--quiet", "--message=Save", "--author=desktop <kitroll@localhost>", f"--date={old}")
    mac.repo.push("desktop")
    other.save(settings="b = 1\n")
    edit_on_github(tmp_path, "machines/desktop/kitroll.toml", "edited there")
    mac.repo.pull("desktop")
    mac.put("settings.toml", "a = 2\n")
    mac.repo.commit("desktop", "desktop: 1 setting")
    github.rename(tmp_path / "gone")  # it works without the network
    assert mac.repo.last_saved("desktop") == datetime.fromisoformat(old)
