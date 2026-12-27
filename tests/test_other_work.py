"""What a save does with everything in the settings repo outside this Mac's folder, from the command line."""

import subprocess
from pathlib import Path

import pytest
from macs import URL, GitHub, Machine

from kitroll.asking import Asker

Capture = pytest.CaptureFixture[str]


@pytest.fixture
def github(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> GitHub:
    return GitHub(tmp_path, monkeypatch)


def saved(github: GitHub, name: str) -> Machine:
    """A Mac with one config file, which is saved."""
    mac = Machine(github, name)
    assert mac.run("add-mac", URL, "--name", name, "--no-confirm") == 0
    mac.write(".zprofile", "export A=1\n")
    mac.keep(".zprofile")
    assert mac.run("save", "--no-confirm") == 0
    return mac


@pytest.mark.parametrize("name", [".gitleaksignore", "machines/laptop/kitroll.toml", "README.md"])
def test_a_save_keeps_what_the_user_changes_elsewhere_while_it_asks(
    name: str, github: GitHub, monkeypatch: pytest.MonkeyPatch, capsys: Capture
) -> None:
    mac = saved(github, "desktop")
    github.edit(name, "# before\n")
    assert mac.run("save", "--no-confirm") == 0
    mac.write(".zprofile", "export A=2\n")
    path, yes = mac.home.repo / name, Asker.yes

    def edits_first(self: Asker, question: str, option: str) -> bool:
        path.write_text("# my own work\n")
        return yes(self, question, option)

    monkeypatch.setattr(Asker, "yes", edits_first)
    assert mac.run("save", typed="y\n") == 1
    assert f"Commit and push them, or undo them:\n  {name}" in mac.screen.getvalue()
    assert path.read_text() == "# my own work\n"
    # This Mac's folder is as it was, so nothing looks saved that isn't
    assert (mac.folder / "files/.zprofile").read_text() == "export A=1\n"


def test_a_save_doesnt_write_to_another_mac_through_a_link(github: GitHub, capsys: Capture) -> None:
    saved(github, "desktop")
    laptop = Machine(github, "laptop")
    assert laptop.run("add-mac", URL, "--name", "laptop", "--no-confirm") == 0
    laptop.keep(".zprofile")
    (laptop.folder / "files").symlink_to("../desktop/files")
    who = ["-c", "user.name=x", "-c", "user.email=x", "-c", "commit.gpgsign=false"]
    for command in (["add", "--all"], ["commit", "--quiet", "-m", "Share"]):
        subprocess.run(["git", "-C", str(laptop.home.repo), *who, *command], check=True)
    laptop.write(".zprofile", "the laptop's own\n")
    capsys.readouterr()
    assert laptop.run("save", "--no-confirm") == 1
    assert "machines/laptop/files: kitroll doesn't take this folder: it is a link" in capsys.readouterr().err
    assert (laptop.home.repo / "machines/desktop/files/.zprofile").read_text() == "export A=1\n"
