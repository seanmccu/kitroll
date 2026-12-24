"""kitroll init and save, from the command line to the settings repo and back: with real git repos, and Macs that each
have a home folder of their own."""

import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest
from macs import SECRET, URL, GitHub, Machine
from shelf import Shelf

from kitroll import all_parts, machine_file, waiting
from kitroll.errors import KitrollError

Capture = pytest.CaptureFixture[str]


@pytest.fixture
def github(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> GitHub:
    return GitHub(tmp_path, monkeypatch)


@pytest.fixture
def desktop(github: GitHub) -> Machine:
    """A Mac that init hasn't set up yet."""
    return Machine(github, "desktop")


@pytest.fixture
def saved(desktop: Machine, capsys: Capture) -> Machine:
    """A Mac that is set up, and has saved one config file."""
    assert desktop.run("init", URL, "--name", "desktop", "--yes") == 0
    desktop.write(".zprofile", "export A=1\n")
    desktop.keep(".zprofile")
    assert desktop.run("save", "--yes") == 0
    capsys.readouterr()
    return desktop


def nothing_left(mac: Machine) -> bool:
    """Whether init left this Mac and the settings repo as they were."""
    return mac.github.commits() == [] and {path.name for path in mac.home.root.iterdir()} <= {"logs", "lock"}


# init


def test_init_saves_the_first_mac(github: GitHub, desktop: Machine, capsys: Capture) -> None:
    assert desktop.run("init", URL, "--name", "desktop", "--yes") == 0
    assert github.files() == {"machines/desktop/kitroll.toml": machine_file.NEW_TEXT}
    assert github.commits() == ["desktop: a new Mac"]
    out, err = capsys.readouterr()
    assert out == (
        "==> To save\n"
        "    kitroll.toml: new\n"
        "==> Saved desktop: a new Mac\n"
        f"    to keep config files too, list them in {desktop.folder / 'kitroll.toml'}, and run kitroll save\n"
    )
    assert err == ""
    assert waiting.read(desktop.home.waiting) == {} and not desktop.home.draft.exists()
    # The settings are written, so that the next command needs none
    assert desktop.run("config", "--json") == 0
    settings = {setting["key"]: setting["value"] for setting in json.loads(capsys.readouterr().out)["settings"]}
    assert settings == {"repo.url": URL, "machine.name": "desktop"}
    assert desktop.run("save", "--yes") == 0
    assert capsys.readouterr().out == "==> Nothing to save\n" and len(github.commits()) == 1


@pytest.mark.parametrize(("typed", "name"), [("\ny\n", "someones-mac-pro-2"), ("laptop\nyes\n", "laptop")])
def test_init_asks_for_the_name_and_whether_to_save(
    typed: str, name: str, github: GitHub, desktop: Machine, capsys: Capture
) -> None:
    """Return takes the computer's name, as a folder can have it."""
    assert desktop.run("init", URL, typed=typed) == 0
    assert list(github.files()) == [f"machines/{name}/kitroll.toml"]
    asked = desktop.screen.getvalue()
    assert "What is this Mac called? It is the name of its folder in the repo [someones-mac-pro-2] " in asked
    assert f"Save this Mac to the settings repo as {name}? [y/N] " in asked


def test_init_changes_nothing_without_a_yes(desktop: Machine, capsys: Capture) -> None:
    assert desktop.run("init", URL, "--name", "desktop", typed="n\n") == 0
    assert capsys.readouterr().out.endswith("==> Nothing was saved, and this Mac isn't set up\n")
    assert nothing_left(desktop)
    # Nobody is there to answer
    for argv, option in ((["--name", "desktop"], "--yes"), (["--yes"], "--name")):
        assert desktop.run("init", URL, *argv) == 1
        assert f"or with {option}\n" in capsys.readouterr().err and nothing_left(desktop)


@pytest.mark.parametrize("name", ["", "My Mac", "../desktop", "-x", "Desktop", "a/b", "café"])
def test_init_refuses_a_name_that_no_folder_should_have(name: str, desktop: Machine, capsys: Capture) -> None:
    assert desktop.run("init", URL, f"--name={name}", "--yes") == 1
    error = "needs an answer" if name == "" else "a Mac's name has only small letters a to z, digits and dashes"
    assert error in capsys.readouterr().err and nothing_left(desktop)


def test_init_refuses_a_repo_that_isnt_private(github: GitHub, desktop: Machine, capsys: Capture) -> None:
    github.why_not_private = ["it is public"]
    assert desktop.run("init", URL, "--name", "desktop", "--yes") == 1
    assert "kitroll: error: it is public\n" in capsys.readouterr().err and nothing_left(desktop)
    # Made public while init was running: the push is checked again
    github.why_not_private = [None, "it is public"]
    assert desktop.run("init", URL, "--name", "desktop", "--yes") == 1
    assert nothing_left(desktop)
    assert desktop.run("init", URL, "--name", "desktop", "--yes") == 0


def test_init_refuses_a_url_with_a_password_and_never_shows_it(desktop: Machine, capsys: Capture) -> None:
    assert desktop.run("init", f"https://you:{SECRET}@example.com/m.git", "--name", "desktop", "--yes") == 1
    out, err = capsys.readouterr()
    assert "the URL has a user name, password or token in it" in err
    assert SECRET not in out + err + desktop.log() and nothing_left(desktop)


def test_init_refuses_a_repo_that_has_macs_in_it(github: GitHub, saved: Machine, capsys: Capture) -> None:
    laptop = Machine(github, "laptop")
    assert laptop.run("init", URL, "--name", "laptop", "--yes") == 1
    err = capsys.readouterr().err
    assert "the settings repo has Macs in it already (desktop): add this one with kitroll join" in err
    assert not laptop.home.repo.exists() and not laptop.home.draft.exists() and not laptop.home.config.exists()


def test_init_refuses_a_folder_it_didnt_make(github: GitHub, desktop: Machine, capsys: Capture) -> None:
    github.edit("machines/desktop/notes.txt", "mine")
    assert desktop.run("init", URL, "--name", "desktop", "--yes") == 1
    assert "the settings repo has a folder for desktop that kitroll didn't make" in capsys.readouterr().err
    assert not desktop.home.draft.exists() and list(github.files()) == ["machines/desktop/notes.txt"]


def test_init_refuses_a_mac_that_is_set_up(saved: Machine, capsys: Capture) -> None:
    assert saved.run("init", URL, "--name", "desktop", "--yes") == 1
    assert "this Mac is set up already" in capsys.readouterr().err and saved.folder.exists()


def test_init_refuses_settings_that_say_something_else(desktop: Machine, capsys: Capture) -> None:
    desktop.write(".kitroll/config.toml", '[machine]\nname = "laptop"\n')
    assert desktop.run("init", URL, "--name", "desktop", "--yes") == 1
    assert f"{desktop.home.config}: machine.name is set, to something else" in capsys.readouterr().err
    assert desktop.github.commits() == [] and not desktop.home.draft.exists()
    # Without --name, it is the Mac's name, and what the file lacks is added
    assert desktop.run("init", URL, "--yes") == 0
    text = desktop.home.config.read_text(encoding="utf-8")
    assert text == f'[machine]\nname = "laptop"\n\n[repo]\nurl = "{URL}"\n'


def test_init_starts_over_after_one_that_was_cut_off(github: GitHub, desktop: Machine) -> None:
    desktop.write(".kitroll/repo.new/half", "a clone")
    assert desktop.run("init", URL, "--name", "desktop", "--yes") == 0
    assert list(github.files()) == ["machines/desktop/kitroll.toml"]


# save


def test_save_shows_what_changed_and_saves_it(github: GitHub, saved: Machine, capsys: Capture) -> None:
    assert github.files("desktop")["files/.zprofile"] == "export A=1\n"
    saved.write(".vimrc", "set number\n")
    saved.write(".profile", "x")
    saved.keep(".zprofile", ".vimrc", ".profile")
    assert saved.run("save", typed="y\n") == 0
    assert capsys.readouterr().out == (
        "==> To save\n"
        "    kitroll.toml: changed\n"
        "    file .profile: new\n"
        "    file .vimrc: new\n"
        "==> Saved desktop: 2 config files, kitroll.toml\n"
    )
    assert saved.screen.getvalue() == "Save this to the settings repo? [y/N] "
    saved.write(".zprofile", "export A=2\n")
    (saved.user / ".vimrc").unlink()
    saved.keep(".zprofile", ".vimrc", ".profile", skip=["file .profile"])
    assert saved.run("save", "--yes") == 0
    assert capsys.readouterr().out == (
        "==> To save\n"
        "    kitroll.toml: changed\n"
        "    file .profile: under skip\n"
        "    file .vimrc: gone\n"
        "    file .zprofile: changed\n"
        "==> Saved desktop: 3 config files, kitroll.toml\n"
    )
    files = github.files("desktop")
    assert files.pop("kitroll.toml") and files == {"files/.zprofile": "export A=2\n"}
    # The history says which Mac it was, and what changed by name
    assert github.git("log", "-1", "--format=%an%n%B", "main").rstrip("\n") == (
        "desktop\ndesktop: 3 config files, kitroll.toml\n\n"
        "kitroll.toml: changed\nfile .profile: under skip\nfile .vimrc: gone\nfile .zprofile: changed"
    )
    commits = github.commits()
    assert saved.run("save") == 0  # it asks nothing if there is nothing to save
    assert capsys.readouterr().out == "==> Nothing to save\n" and github.commits() == commits
    assert "export A" not in saved.log()


def test_save_changes_nothing_without_a_yes(github: GitHub, saved: Machine, capsys: Capture) -> None:
    saved.write(".zprofile", "changed")
    before = github.commits()
    assert saved.run("save", typed="\n") == 0
    assert capsys.readouterr().out.endswith("==> Nothing was saved\n")
    assert saved.run("save") == 1 and "or with --yes" in capsys.readouterr().err
    assert saved.run("save", "--quiet", typed="y\n") == 1
    assert github.commits() == before and (saved.folder / "files/.zprofile").read_text() == "export A=1\n"


def test_save_with_quiet_says_nothing_if_all_is_well(github: GitHub, saved: Machine, capsys: Capture) -> None:
    saved.write(".zprofile", "changed")
    assert saved.run("save", "--yes", "--quiet") == 0
    assert capsys.readouterr() == ("", "") and github.files("desktop")["files/.zprofile"] == "changed"


def test_a_secret_stops_a_save_before_anything_is_committed(github: GitHub, saved: Machine, capsys: Capture) -> None:
    before = github.commits()
    saved.write(".zprofile", f"export TOKEN={SECRET}\n")
    saved.keep(".zprofile", ".vimrc")
    assert saved.run("save", "--yes") == 1
    out, err = capsys.readouterr()
    assert "gitleaks found what looks like a secret" in err and "machines/desktop/files/.zprofile:made-up:1" in err
    assert SECRET not in out + err + saved.log()
    assert github.commits() == before
    # The folder is as it was, or status would take the secret for something saved. The user's own edit stays
    assert (saved.folder / "files/.zprofile").read_text() == "export A=1\n"
    assert ".vimrc" in (saved.folder / "kitroll.toml").read_text()
    saved.write(".zprofile", "export A=2\n")
    assert saved.run("save", "--yes") == 0
    assert github.files("desktop")["files/.zprofile"] == "export A=2\n"


def test_what_couldnt_be_pushed_goes_out_with_the_next_save(github: GitHub, saved: Machine, capsys: Capture) -> None:
    before = github.commits()
    saved.write(".zprofile", "changed")
    github.why_not_private = ["it is public"]
    assert saved.run("save", "--yes") == 1
    assert "kitroll: error: it is public\n" in capsys.readouterr().err and github.commits() == before
    assert saved.run("save") == 0
    assert capsys.readouterr().out == "==> Nothing to save\n"
    assert github.files("desktop")["files/.zprofile"] == "changed"


def test_a_save_goes_by_the_kitroll_toml_on_github(github: GitHub, saved: Machine, capsys: Capture) -> None:
    saved.write(".vimrc", "set number\n")
    github.edit("machines/desktop/kitroll.toml", 'files = [".zprofile", ".vimrc"]\n')
    assert saved.run("save", "--yes") == 0
    assert capsys.readouterr().out == "==> To save\n    file .vimrc: new\n==> Saved desktop: 1 config file\n"
    assert github.files("desktop")["files/.vimrc"] == "set number\n"
    # Edited here as well: kitroll doesn't choose
    github.edit("machines/desktop/kitroll.toml", 'files = [".zprofile"]\n')
    saved.keep(".zprofile", ".vimrc", ".profile")
    before = github.commits()
    assert saved.run("save", "--yes") == 1
    assert "changed both on this Mac and on GitHub:\n  machines/desktop/kitroll.toml\n" in capsys.readouterr().err
    assert github.commits() == before and ".profile" in (saved.folder / "kitroll.toml").read_text()


@pytest.mark.parametrize("argv", [("init", URL, "--name", "desktop", "--yes"), ("save", "--yes")])
def test_two_kitrolls_never_change_something_at_once(
    argv: tuple[str, ...], request: pytest.FixtureRequest, desktop: Machine, monkeypatch: pytest.MonkeyPatch
) -> None:
    if argv[0] != "init":
        request.getfixturevalue("saved")
    held = []

    @contextmanager
    def hold(path: Path, waiting: Callable[[], None]) -> Iterator[None]:
        before = desktop.github.commits()
        yield
        held.append((path, desktop.github.commits() == before))

    monkeypatch.setattr("kitroll.commands.hold", hold)
    desktop.write(".zprofile", "changed")
    assert desktop.run(*argv) == 0
    assert held == [(desktop.home.lock, False)]  # what it did happened while it had the lock


def test_a_save_leaves_the_folders_of_other_macs(github: GitHub, saved: Machine) -> None:
    laptop = Machine(github, "laptop")
    laptop.take_over()
    laptop.write(".zprofile", "the laptop's")
    laptop.keep(".zprofile")
    assert laptop.run("save", "--yes") == 0
    assert github.files("desktop")["files/.zprofile"] == "export A=1\n"
    assert github.files("laptop")["files/.zprofile"] == "the laptop's"
    # The desktop doesn't have the laptop's commit yet
    of_laptop = github.files("laptop")
    saved.write(".zprofile", "export A=2\n")
    assert saved.run("save", "--yes") == 0
    assert github.files("laptop") == of_laptop and github.files("desktop")["files/.zprofile"] == "export A=2\n"
    assert not (saved.user / ".vimrc").exists() and (saved.user / ".zprofile").read_text() == "export A=2\n"


def test_a_save_leaves_what_waits_and_says_so(github: GitHub, saved: Machine, capsys: Capture) -> None:
    """A new Mac takes over the folder of the old one, and is saved before its first apply."""
    new = Machine(github, "new")
    new.name = "desktop"
    new.folder = new.home.repo / "machines/desktop"
    new.take_over()
    assert new.run("save", "--yes") == 0
    assert capsys.readouterr().out == "==> Waiting for an apply\n    file .zprofile\n==> Nothing to save\n"
    assert github.files("desktop")["files/.zprofile"] == "export A=1\n"
    waiting.write(new.home.waiting, {"file .zprofile": "no space left"})
    assert new.run("save", "--yes") == 0
    assert "    file .zprofile: no space left\n" in capsys.readouterr().out
    # The same by hand. Then nothing waits, whether there is something else to save or not
    new.write(".zprofile", "export A=1\n")
    assert new.run("save", "--yes") == 0
    assert waiting.read(new.home.waiting) == {}
    waiting.write(new.home.waiting, {"file .zprofile": "no space left"})
    new.write(".vimrc")
    new.keep(".zprofile", ".vimrc")
    assert new.run("save", "--yes") == 0
    assert waiting.read(new.home.waiting) == {}


def test_an_unknown_line_in_kitroll_toml_is_an_error_that_names_it(saved: Machine, capsys: Capture) -> None:
    file = saved.folder / "kitroll.toml"
    file.write_text(f'fils = ["{SECRET}"]\n', encoding="utf-8")
    assert saved.run("save", "--yes") == 1
    err = capsys.readouterr().err
    assert f"kitroll: error: {file}: fils isn't a key kitroll knows\n" in err and SECRET not in err


@pytest.mark.parametrize(
    ("config", "error"),
    [
        ('[repo]\nurl = "https://example.com/other.git"\n[machine]\nname = "desktop"\n', "names another repo"),
        (f'[repo]\nurl = "{URL}"\n', "the settings don't say which Mac this is"),
        (f'[repo]\nurl = "{URL}"\n[machine]\nname = "laptop"\n', "the settings repo has no Mac called laptop"),
        (f'[repo]\nurl = "{URL}"\n[machine]\nname = "../x"\n', "the settings repo has no Mac called ../x"),
    ],
)
def test_save_refuses_settings_that_dont_fit_the_clone(
    config: str, error: str, saved: Machine, capsys: Capture
) -> None:
    saved.home.config.write_text(config, encoding="utf-8")
    assert saved.run("save", "--yes") == 1
    assert error in capsys.readouterr().err


def test_save_needs_a_mac_that_is_set_up(desktop: Machine, capsys: Capture) -> None:
    assert desktop.run("save", "--yes") == 1
    assert "this Mac isn't set up yet: run kitroll init <repo-url>" in capsys.readouterr().err


# Any part


@pytest.fixture
def shelf(monkeypatch: pytest.MonkeyPatch) -> Shelf:
    """A made-up part, next to the real ones."""
    shelf = Shelf({"setting dock size": "64", "setting dock color": "red"}, "setting")
    monkeypatch.setattr(all_parts, "PARTS", (*all_parts.PARTS, lambda _: shelf))
    return shelf


def test_a_made_up_part_is_saved_and_its_values_are_shown_and_not_logged(
    shelf: Shelf, github: GitHub, saved: Machine, capsys: Capture
) -> None:
    shelf.mac = {"setting dock size": "45", "setting dock corner": "left-5"}
    assert saved.run("save", "--yes") == 0
    assert capsys.readouterr().out == (
        "==> To save\n"
        "    setting dock color: gone\n"
        "    setting dock corner: new: left-5\n"
        "    setting dock size: 64 -> 45\n"
        "==> Saved desktop: 3 settings\n"
    )
    assert json.loads(github.files("desktop")["setting.json"]) == shelf.mac
    assert "left-5" not in saved.log() and "64 -> 45" not in saved.log()
    assert "left-5" not in github.git("log", "--format=%B", "main")


def test_a_part_that_cant_be_read_fails_and_the_others_are_saved(
    shelf: Shelf, github: GitHub, saved: Machine, capsys: Capture
) -> None:
    shelf.unreadable = KitrollError("no answer", unlogged=f":\n{SECRET}")
    saved.write(".zprofile", "changed")
    assert saved.run("save", "--yes") == 1
    out = capsys.readouterr().out
    assert f"    FAIL settings were left alone: no answer: {SECRET}\n" in out and SECRET not in saved.log()
    assert github.files("desktop")["files/.zprofile"] == "changed"
    assert json.loads(github.files("desktop")["setting.json"]) == {
        "setting dock size": "64",
        "setting dock color": "red",
    }


def test_a_folder_that_cant_be_written_is_put_back(
    shelf: Shelf, saved: Machine, capsys: Capture, monkeypatch: pytest.MonkeyPatch
) -> None:
    def store(*_: object) -> None:
        raise OSError("no space left")

    monkeypatch.setattr(shelf, "store", store)
    shelf.mac = {"setting dock size": "45"}
    saved.write(".zprofile", "changed")
    assert saved.run("save", "--yes") == 1
    assert "kitroll: error: no space left\n" in capsys.readouterr().err
    # Or the next command would take the half of it that was written for something saved
    assert (saved.folder / "files/.zprofile").read_text() == "export A=1\n"
