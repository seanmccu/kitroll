"""The commands with config files that aren't under files in kitroll.toml, and with links."""

import json
from pathlib import Path

import pytest
from macs import URL, GitHub, Machine

from kitroll import waiting

Capture = pytest.CaptureFixture[str]
FILE = "files/.zprofile"


@pytest.fixture
def github(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> GitHub:
    return GitHub(tmp_path, monkeypatch)


@pytest.fixture
def saved(github: GitHub, capsys: Capture) -> Machine:
    """A Mac that has saved .zprofile."""
    mac = Machine(github, "desktop")
    assert mac.run("add", URL, "--name", "desktop", "--no-confirm") == 0
    mac.write(".zprofile", "saved\n")
    mac.keep(".zprofile")
    assert mac.run("save", "--no-confirm") == 0
    capsys.readouterr()
    return mac


def test_a_restore_leaves_a_file_that_was_taken_off_the_list_and_the_next_save_takes_it_out(
    github: GitHub, saved: Machine, capsys: Capture
) -> None:
    saved.keep()
    saved.write(".zprofile", "the work of a week\n")
    assert saved.run("restore", "--no-confirm") == 0
    out = capsys.readouterr().out
    assert out == "==> Nothing to restore\n==> 1 step is left to you: run kitroll checklist\n"
    assert (saved.user / ".zprofile").read_text() == "the work of a week\n" and not saved.home.backup.exists()

    assert saved.run("checklist") == 0
    assert capsys.readouterr().out == (
        '==> Step 1 of 1: add ".zprofile" to files in kitroll.toml\n'
        "    to keep it. Otherwise the next save takes it out of the settings repo\n"
    )
    assert saved.run("status", "--json") == 0
    status = json.loads(capsys.readouterr().out)
    assert {"name": "file .zprofile", "change": "gone"} in status["to_save"] and status["waiting"] == []

    assert saved.run("save", "--no-confirm") == 0
    assert FILE not in github.files("desktop") and waiting.read(saved.home.waiting) == {}
    capsys.readouterr()
    assert saved.run("checklist") == 0
    assert capsys.readouterr().out == "==> Nothing is left to you\n"


def test_a_restore_leaves_a_file_that_isnt_on_the_list(github: GitHub, saved: Machine) -> None:
    github.edit("machines/desktop/kitroll.toml", "files = []\n")
    saved.user.rename(saved.user.with_name("old"))
    new = Machine(github, "desktop")
    new.write(".zprofile", "from an installer\n")
    assert new.run("restore", URL, "--no-confirm") == 0
    assert (new.user / ".zprofile").read_text() == "from an installer\n"
    # The step is to list it, and then the restore gets it
    new.keep(".zprofile")
    assert new.run("restore", "--no-confirm") == 0
    assert (new.user / ".zprofile").read_text() == "saved\n"
    assert [path.read_text() for path in new.home.backup.glob(f"*/{FILE}")] == ["from an installer\n"]


@pytest.mark.parametrize("argv", [("save", "--no-confirm"), ("restore", "--no-confirm"), ("compare",)])
def test_an_edit_through_a_link_into_the_clone_isnt_lost(
    argv: tuple[str, ...], github: GitHub, saved: Machine, capsys: Capture
) -> None:
    """Other tools for config files link the one at home to the one in the repo."""
    home = saved.user / ".zprofile"
    home.unlink()
    home.symlink_to(saved.folder / FILE)
    home.write_text("new work\n")
    assert saved.run(*argv) == 1
    assert ".zprofile: a link into " in capsys.readouterr().err
    assert home.read_text() == "new work\n"
    # As the error says
    home.unlink()
    home.write_text("new work\n")
    assert saved.run("save", "--no-confirm") == 0
    assert github.files("desktop")[FILE] == "new work\n"


def test_a_mistake_in_kitroll_toml_can_be_fixed_on_github(github: GitHub, saved: Machine, capsys: Capture) -> None:
    github.edit("machines/desktop/kitroll.toml", "files = 1\n")
    assert saved.run("save", "--no-confirm") == 1
    assert "files must be a list of texts" in capsys.readouterr().err
    github.edit("machines/desktop/kitroll.toml", 'files = [".zprofile"]\n')
    assert saved.run("save", "--no-confirm") == 0


def test_a_link_to_a_file_that_kitroll_never_takes_isnt_saved(github: GitHub, saved: Machine, capsys: Capture) -> None:
    saved.write(".netrc", "machine example.com login me password made-up\n")
    (saved.user / "netrc").symlink_to(".netrc")
    saved.keep(".zprofile", "netrc")
    assert saved.run("save", "--no-confirm") == 1
    assert "files in kitroll.toml: netrc: it leads to .netrc: it may hold a secret\n" in capsys.readouterr().err
    assert github.files("desktop").keys() == {"checklist.toml", "kitroll.toml", FILE}
