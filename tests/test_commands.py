"""kitroll add, restore, save, restore, compare and status, from the command line to the settings repo and back:
with real git repos, and Macs that each have a home folder of their own."""

import json
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
import system
from apples import tile
from brew import INSTALL, Brew
from bundles import install
from defaults import from_xml
from macs import SECRET, URL, GitHub, Machine, changing
from privacy import REFUSED
from shelf import Shelf

from kitroll import all_parts, app_commands, cli, commands, machine_file, progress, waiting
from kitroll.asking import Asker
from kitroll.config_files import ConfigFiles
from kitroll.errors import KitrollError
from kitroll.lock import hold
from kitroll.parts import Commands, Item
from kitroll.permissions import PANES as ALLOWED_IN
from kitroll.runner import Completed
from kitroll.settings_repo import SettingsRepo

Capture = pytest.CaptureFixture[str]


@pytest.fixture
def github(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> GitHub:
    return GitHub(tmp_path, monkeypatch)


@pytest.fixture
def desktop(github: GitHub) -> Machine:
    """A Mac that isn't set up yet."""
    return Machine(github, "desktop")


@pytest.fixture
def saved(desktop: Machine, capsys: Capture) -> Machine:
    """A Mac that is set up, and has saved one config file."""
    assert desktop.run("add", URL, "--name", "desktop", "--no-confirm") == 0
    desktop.write(".zprofile", "export A=1\n")
    desktop.keep(".zprofile")
    assert desktop.run("save", "--no-confirm") == 0
    capsys.readouterr()
    return desktop


def nothing_left(mac: Machine, before: Sequence[str] = ()) -> bool:
    """Whether add or restore left this Mac and the settings repo as they were, with these commits."""
    left = {path.name for path in mac.home.root.iterdir()}
    return mac.github.commits() == list(before) and left <= {"logs", "lock"}


# add


def test_add_saves_the_first_mac(github: GitHub, desktop: Machine, capsys: Capture) -> None:
    assert desktop.run("add", URL, "--name", "desktop", "--no-confirm") == 0
    files = github.files("desktop")
    assert files == {
        "checklist.toml": "[system]\npower_ac_sleep = 0\nremote_login = true\n",
        "kitroll.toml": machine_file.NEW_TEXT,
    }
    assert github.commits() == ["desktop: a new Mac, 2 system settings"]
    out, err = capsys.readouterr()
    assert out == (
        "==> To save\n"
        "    kitroll.toml: new\n"
        "    system power_ac_sleep: new: 0\n"
        "    system remote_login: new: on\n"
        "==> Saved desktop: a new Mac, 2 system settings\n"
        f"    to keep config files too, list them in {desktop.folder / 'kitroll.toml'}, and run kitroll save\n"
    )
    assert err == ""
    assert waiting.read(desktop.home.waiting) == {} and not desktop.home.draft.exists()
    # The settings are written, so that the next command needs none
    assert desktop.run("config", "--json") == 0
    settings = {setting["key"]: setting["value"] for setting in json.loads(capsys.readouterr().out)["settings"]}
    assert settings == {"repo.url": URL, "machine.name": "desktop"}
    assert desktop.run("save", "--no-confirm") == 0
    assert capsys.readouterr().out == "==> Nothing to save\n" and len(github.commits()) == 1


@pytest.mark.parametrize(("typed", "name"), [("\ny\n", "someones-mac-pro-2"), ("laptop\nyes\n", "laptop")])
def test_add_asks_for_the_name_and_whether_to_add_it(typed: str, name: str, github: GitHub, desktop: Machine) -> None:
    """Return takes the computer's name, as a folder can have it."""
    assert desktop.run("add", URL, typed=typed, editor="true") == 0
    assert github.files(name).keys() == {"kitroll.toml", "checklist.toml"}
    asked = desktop.screen.getvalue()
    assert "kitroll: waiting until you close the list in your editor\n" in asked
    assert "What is this Mac called? It is the name of its folder in the repo [someones-mac-pro-2] " in asked
    assert asked.endswith(f"Add this Mac to the settings repo as {name}, the first one in it? [y/N] ")


def test_add_asks_again_after_an_answer_that_isnt_a_name(github: GitHub, desktop: Machine) -> None:
    assert desktop.run("add", URL, typed="My Mac\n-x\nlaptop\ny\n", editor="true") == 0
    assert github.files("laptop").keys() == {"kitroll.toml", "checklist.toml"}
    question = "What is this Mac called? It is the name of its folder in the repo [someones-mac-pro-2] "
    why = "kitroll: a Mac's name has only small letters a to z, digits and dashes, and doesn't start with a dash\n"
    assert desktop.screen.getvalue().startswith(f"{question}{why}{question}{why}{question}kitroll: waiting until")
    assert "My Mac" not in desktop.log()


def test_the_name_that_return_takes_always_fits(github: GitHub, desktop: Machine) -> None:
    """Or the question would never end."""
    desktop.system.set(system.NAME, "-日本語-\n")
    assert desktop.run("add", URL, typed="\ny\n", editor="true") == 0
    assert "in the repo [mac] " in desktop.screen.getvalue() and github.files("mac")


def test_add_saves_a_later_mac_to_a_folder_of_its_own(github: GitHub, new: Machine, capsys: Capture) -> None:
    github.edit("machines/attic/kitroll.toml", "")
    commits, desktops = github.commits(), github.files("desktop")
    new.brew.here = ['brew "tool"']
    assert new.run("add", URL, "--name", "laptop", "--no-confirm") == 0
    folder = new.home.repo / "machines/laptop"
    assert capsys.readouterr().out == (
        "==> To save\n"
        "    kitroll.toml: new\n"
        "    brew tool: new\n"
        "    system power_ac_sleep: new: 0\n"
        "    system remote_login: new: on\n"
        "==> Saved laptop: a new Mac, 1 app, 2 system settings\n"
        f"    to keep config files too, list them in {folder / 'kitroll.toml'}, and run kitroll save\n"
    )
    assert github.files("laptop").keys() == {"Brewfile", "checklist.toml", "kitroll.toml"}
    assert github.files("desktop") == desktops
    assert github.commits() == ["laptop: a new Mac, 1 app, 2 system settings", *commits]
    assert waiting.read(new.home.waiting) == {}
    assert new.run("save") == 0
    assert capsys.readouterr().out == "==> Nothing to save\n"


def test_add_changes_nothing_without_a_yes(github: GitHub, new: Machine, capsys: Capture) -> None:
    before = github.commits()
    # The question names the Macs that are there, for somebody with more than one settings repo
    question = "Add this Mac to the settings repo as laptop, next to desktop? [y/N] "
    for typed, code in (("n\n", 0), ("\n", 0), ("", 1)):  # and Ctrl+D
        assert new.run("add", URL, "--name", "laptop", typed=typed, editor="true") == code
        said = "==> To save\n    2 system settings\n    kitroll.toml: new\n"
        assert capsys.readouterr().out == said + ("" if code else f"{NOT_ADDED}\n")
        assert question in new.screen.getvalue() and nothing_left(new, before)


@pytest.mark.parametrize(
    ("argv", "typed", "option"),
    [
        (["--name", "laptop"], None, "--no-confirm"),
        (["--name", "laptop", "--quiet"], "y\n", "--no-confirm"),
        (["--no-confirm"], None, "--name"),
    ],
)
def test_add_needs_somebody_to_answer_or_the_option_to_use_instead(
    argv: list[str], typed: str | None, option: str, github: GitHub, new: Machine, tmp_path: Path, capsys: Capture
) -> None:
    opened = tmp_path / "opened"
    assert new.run("add", URL, *argv, typed=typed, editor=f"touch {opened}") == 1
    assert f"or use {option}\n" in capsys.readouterr().err + new.screen.getvalue()
    assert nothing_left(new, github.commits()) and not opened.exists()


# The list of add in the editor


NOT_ADDED = "==> Nothing was saved, and this Mac isn't set up"
PRIVATE = "made-up-private-value"


@pytest.fixture
def adding(new: Machine) -> Machine:
    """A new Mac with two command line tools and two apps that have settings."""
    with_apps(new, viewer={"theme": PRIVATE, "wrapLines": True}, editor={"theme": "made-up-value"})
    new.brew.here += ['brew "tool"', 'brew "other"']
    return new


def objects(github: GitHub) -> str:
    """Everything in the settings repo, also what only an earlier commit has, or none."""
    listed = github.git("cat-file", "--batch-all-objects", "--batch-check").splitlines()
    names = [line.split()[0] for line in listed if line.split()[1] != "tree"]
    return "".join(github.git("cat-file", "-p", name) for name in names)


def test_add_opens_a_list_of_what_it_is_going_to_save(adding: Machine, tmp_path: Path) -> None:
    seen = tmp_path / "seen"
    assert adding.run("add", URL, "--name", "laptop", typed="n\n", editor=changing(f"tee {seen}")) == 0
    lines = seen.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "# This is what kitroll found on this Mac and is going to save. Delete the"
    assert lines[lines.index("") :] == [
        "",
        "# 4 apps",
        "brew other",
        "brew tool",
        "cask editor",
        "cask viewer",
        "",
        "# 3 app settings",
        "setting com.example.editor  # 1 app setting",
        "#     theme",
        "setting com.example.viewer  # 2 app settings",
        "#     theme, wrapLines",
        "",
        "# 2 system settings",
        "system power_ac_sleep  # 0",
        "system remote_login  # on",
    ]


def test_what_the_user_deletes_from_the_list_is_left_out_for_good(
    github: GitHub, adding: Machine, capsys: Capture
) -> None:
    editor = changing("grep -v -e '^brew tool' -e '^setting com.example.viewer' -e '^system remote'")
    assert adding.run("add", URL, "--name", "laptop", typed="y\n", editor=editor) == 0
    folder = adding.home.repo / "machines/laptop"
    assert capsys.readouterr().out == (
        "==> To save\n"
        "    3 apps, 1 app setting, 1 system setting\n"
        "    kitroll.toml: new\n"
        "==> Left out from now on, under skip in kitroll.toml\n"
        "    brew tool\n"
        "    setting com.example.viewer\n"
        "    system remote_login\n"
        "==> Saved laptop: a new Mac, 3 apps, 1 app setting, 1 system setting\n"
        f"    to keep config files too, list them in {folder / 'kitroll.toml'}, and run kitroll save\n"
    )
    files = github.files("laptop")
    assert files["Brewfile"] == 'brew "other"\ncask "editor"\ncask "viewer"\n'
    assert files["checklist.toml"] == "[system]\npower_ac_sleep = 0\n"
    choices = machine_file.read(folder / "kitroll.toml")
    assert choices.skip == ("brew tool", "setting com.example.viewer", "system remote_login")
    # No commit ever had it
    assert "made-up-value" in objects(github) and PRIVATE not in objects(github)
    # A later save leaves it out too, with what the app has by then
    adding.defaults.set("com.example.viewer", {"theme": PRIVATE, "wrapLines": False, "showRuler": True})
    assert adding.run("save", "--no-confirm") == 0
    assert capsys.readouterr().out == "==> Nothing to save\n"
    assert PRIVATE not in objects(github)


@pytest.mark.parametrize("command", ["true", "grep '^#'", "echo; echo '  # brew tool'"])
def test_a_list_with_nothing_left_in_it_stops_add(
    command: str, github: GitHub, adding: Machine, capsys: Capture
) -> None:
    before = github.commits()
    assert adding.run("add", URL, "--name", "laptop", typed="y\n", editor=changing(command)) == 0
    assert capsys.readouterr().out == f"{NOT_ADDED}\n"
    assert "Add this Mac" not in adding.screen.getvalue() and nothing_left(adding, before)


def test_a_line_that_isnt_in_the_list_is_named_and_the_users_changes_are_kept(
    github: GitHub, adding: Machine, tmp_path: Path, capsys: Capture
) -> None:
    again = tmp_path / "again"
    editor = changing(
        f"if [ -e {again} ]; then grep -v {PRIVATE}; else touch {again}; echo {PRIVATE}; grep -v tool; fi"
    )
    assert adding.run("add", URL, "--name", "laptop", typed="\ny\n", editor=editor) == 0
    out = capsys.readouterr().out
    assert out.startswith(f"    !! line 1 isn't in the list: {PRIVATE}\n==> To save\n")
    assert "Stop here, and lose what you changed in the list? [y/N] " in adding.screen.getvalue()
    # Its first change is still there after the second
    assert "tool" not in github.files("laptop")["Brewfile"]
    assert "line 1 isn't in the list: ***\n" in adding.log() and PRIVATE not in adding.log()


def test_the_user_can_give_up_on_a_list_with_an_unknown_line(github: GitHub, adding: Machine, capsys: Capture) -> None:
    before = github.commits()
    assert adding.run("add", URL, "--name", "laptop", typed="y\n", editor=changing("cat; echo brew tol")) == 0
    out = capsys.readouterr().out
    assert "isn't in the list: brew tol\n" in out and out.endswith(f"{NOT_ADDED}\n") and nothing_left(adding, before)


def test_the_list_is_only_for_the_user_and_is_gone_afterwards(
    adding: Machine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "temporary").mkdir()
    monkeypatch.setenv("TMPDIR", str(tmp_path / "temporary"))
    monkeypatch.setattr("tempfile.tempdir", None)  # where it remembers the folder
    seen = tmp_path / "seen"
    editor = f'look() {{ ls -ld "$(dirname "$1")" > {seen}; echo "$1" >> {seen}; }}; look'
    assert adding.run("add", URL, "--name", "laptop", typed="y\n", editor=editor) == 0
    mode, path = seen.read_text(encoding="utf-8").splitlines()
    assert mode.startswith("drwx------")
    assert path.startswith(str(tmp_path / "temporary")) and not Path(path).parent.exists()
    assert "made-up-value" not in adding.log() and PRIVATE not in adding.log()


@pytest.mark.parametrize("code", [126, 127])
def test_an_editor_that_doesnt_start_is_an_error(code: int, github: GitHub, adding: Machine) -> None:
    before = github.commits()
    assert adding.run("add", URL, "--name", "laptop", typed="y\n", editor=f"exit {code};") == 1
    assert f"kitroll: error: your editor couldn't be started (exit {code})" in adding.screen.getvalue()
    assert nothing_left(adding, before)


def test_what_the_user_saved_counts_whatever_the_editor_ends_with(github: GitHub, adding: Machine) -> None:
    """Apple's vi ends with 1 after any typo, also if the file was saved after it."""
    editor = f'fail() {{ {changing("grep -v tool")} "$1"; return 1; }}; fail'
    assert adding.run("add", URL, "--name", "laptop", typed="y\n", editor=editor) == 0
    assert "tool" not in github.files("laptop")["Brewfile"]


def test_a_secret_can_be_deleted_from_the_list_the_next_time(github: GitHub, adding: Machine) -> None:
    """The list that the user changed is gone by then, and so is the new kitroll.toml."""
    before = github.commits()
    adding.defaults.set("com.example.viewer", {"theme": SECRET})
    assert adding.run("add", URL, "--name", "laptop", typed="y\n", editor="true") == 1
    error = adding.screen.getvalue()
    assert "gitleaks found what looks like a secret, so nothing was saved" in error
    assert "delete its line from the list" in error and nothing_left(adding, before)
    editor = changing("grep -v com.example.viewer")
    assert adding.run("add", URL, "--name", "laptop", typed="y\n", editor=editor) == 0
    assert SECRET not in objects(github)


def test_add_opens_no_editor_if_there_is_nothing_to_choose_from(new: Machine, tmp_path: Path) -> None:
    at_defaults(new)
    opened = tmp_path / "opened"
    assert new.run("add", URL, "--name", "laptop", typed="y\n", editor=f"touch {opened};") == 0
    assert new.home.repo.exists() and not opened.exists()


@pytest.mark.parametrize("name", ["", "My Mac", "../desktop", "-x", "Desktop", "a/b", "café"])
def test_add_refuses_a_name_that_no_folder_should_have(name: str, desktop: Machine, capsys: Capture) -> None:
    assert desktop.run("add", URL, f"--name={name}", "--no-confirm") == 1
    error = "needs an answer" if name == "" else "a Mac's name has only small letters a to z, digits and dashes"
    assert error in capsys.readouterr().err and nothing_left(desktop)


def test_add_refuses_the_name_of_a_mac_that_is_in_the_repo(github: GitHub, new: Machine, capsys: Capture) -> None:
    before, files = github.commits(), github.files()
    assert new.run("add", URL, "--name", "desktop", "--no-confirm") == 1
    assert (
        "the settings repo has a Mac called desktop already. If this Mac is that one, run kitroll restore "
        f"{URL} --name desktop. If not, give it another name\n"
    ) in capsys.readouterr().err
    assert nothing_left(new, before) and github.files() == files


def test_add_refuses_a_repo_that_isnt_private(github: GitHub, desktop: Machine, capsys: Capture) -> None:
    github.why_not_private = ["it is public"]
    assert desktop.run("add", URL, "--name", "desktop", "--no-confirm") == 1
    assert "kitroll: error: it is public\n" in capsys.readouterr().err and nothing_left(desktop)
    # Made public while add was running: the push is checked again
    github.why_not_private = [None, "it is public"]
    assert desktop.run("add", URL, "--name", "desktop", "--no-confirm") == 1
    assert nothing_left(desktop)
    assert desktop.run("add", URL, "--name", "desktop", "--no-confirm") == 0


def test_add_says_what_it_is_for_if_it_gets_an_app(desktop: Machine, capsys: Capture) -> None:
    assert desktop.run("add", "viewer") == 1
    assert "needs the URL of your settings repo. New apps" in capsys.readouterr().err
    assert not desktop.home.repo.exists()


def test_add_refuses_a_url_with_a_password_and_never_shows_it(desktop: Machine, capsys: Capture) -> None:
    assert desktop.run("add", f"https://you:{SECRET}@example.com/m.git", "--name", "desktop", "--no-confirm") == 1
    out, err = capsys.readouterr()
    assert "the URL has a user name, password or token in it" in err
    assert SECRET not in out + err + desktop.log() and nothing_left(desktop)


def test_add_refuses_a_folder_it_didnt_make(github: GitHub, desktop: Machine, capsys: Capture) -> None:
    github.edit("machines/desktop/notes.txt", "mine")
    assert desktop.run("add", URL, "--name", "desktop", "--no-confirm") == 1
    assert "the settings repo has a folder for desktop that kitroll didn't make" in capsys.readouterr().err
    assert not desktop.home.draft.exists() and list(github.files()) == ["machines/desktop/notes.txt"]


@pytest.mark.parametrize("command", [["add", "--name", "laptop"], ["restore"]])
def test_a_mac_that_is_set_up_isnt_set_up_again(
    command: list[str], github: GitHub, saved: Machine, capsys: Capture
) -> None:
    before = github.commits()
    assert saved.run(*command, URL, "--no-confirm") == 1
    assert "this Mac is set up already" in capsys.readouterr().err
    assert github.commits() == before and saved.folder.exists() and waiting.read(saved.home.waiting) == {}


def test_add_refuses_settings_that_say_something_else(desktop: Machine, capsys: Capture) -> None:
    desktop.write(".kitroll/config.toml", '[machine]\nname = "laptop"\n')
    assert desktop.run("add", URL, "--name", "desktop", "--no-confirm") == 1
    assert f"{desktop.home.config}: machine.name is set, to something else" in capsys.readouterr().err
    assert desktop.github.commits() == [] and not desktop.home.draft.exists()
    # Without --name, it is the Mac's name, and what the file lacks is added
    assert desktop.run("add", URL, "--no-confirm") == 0
    text = desktop.home.config.read_text(encoding="utf-8")
    assert text == f'[machine]\nname = "laptop"\n\n[repo]\nurl = "{URL}"\n'


def test_add_starts_over_after_one_that_was_cut_off(github: GitHub, desktop: Machine) -> None:
    desktop.write(".kitroll/repo.new/half", "a clone")
    assert desktop.run("add", URL, "--name", "desktop", "--no-confirm") == 0
    assert github.files().keys() == {"machines/desktop/kitroll.toml", "machines/desktop/checklist.toml"}


# restore


@pytest.fixture
def new(github: GitHub, saved: Machine) -> Machine:
    """Another Mac, or the desktop after it was wiped. The settings repo has the desktop's folder."""
    return Machine(github, "new")


RESTORE_IT = "Restore this on this Mac? [y/N] "
ONLY_ONE = "==> The only Mac in the settings repo is desktop\n"
AS_DESKTOP = "==> This Mac is set up as desktop\n    to do the rest later, run kitroll restore\n"


@pytest.mark.parametrize(
    ("argv", "typed", "says"),
    [
        (["--name", "desktop"], "y\n", ""),
        (["--name", "desktop", "--no-confirm"], None, ""),  # nobody is there to answer
        ([], "y\n", ONLY_ONE),
    ],
)
def test_restore_with_a_url_makes_this_mac_one_of_the_repo_and_restores_what_that_has(
    argv: list[str], typed: str | None, says: str, github: GitHub, saved: Machine, new: Machine, capsys: Capture
) -> None:
    saved.brew.here = ['cask "viewer"']
    assert saved.run("save", "--no-confirm") == 0
    if not says:
        github.edit("machines/attic/kitroll.toml", "")
    capsys.readouterr()
    commits, files = github.commits(), github.files()
    assert new.run("restore", URL, *argv, typed=typed) == 0
    assert capsys.readouterr() == (
        f"{says}{AS_DESKTOP}"
        "==> To restore\n"
        "    file .zprofile: new\n"
        "    cask viewer: new\n"
        "==> Changing this Mac\n"
        "    ok file .zprofile\n"
        "    ok cask viewer\n",
        "",
    )
    assert new.screen.getvalue() == (RESTORE_IT if typed else "")  # it asks nothing else
    assert (new.user / ".zprofile").read_text() == "export A=1\n" and new.brew.here == ['cask "viewer"']
    assert waiting.read(new.home.waiting) == {} and not new.home.draft.exists()
    # The folder is as it was, and the settings are written
    assert github.commits() == commits and github.files() == files
    assert new.run("status", "--json") == 0
    seen = json.loads(capsys.readouterr().out)
    assert (seen["machine"], seen["to_save"], seen["waiting"]) == ("desktop", [], [])


@pytest.mark.parametrize(("typed", "code"), [("n\n", 0), ("", 1), (None, cli.STOPPED)])
def test_what_setup_didnt_restore_waits_for_kitroll_restore(
    typed: str | None, code: int, github: GitHub, new: Machine, monkeypatch: pytest.MonkeyPatch, capsys: Capture
) -> None:
    """After a no, Ctrl+D or Ctrl+C at its question."""
    commits, files = github.commits(), github.files()

    def stop(*_: object) -> bool:
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        if typed is None:
            patch.setattr(Asker, "yes", stop)
        assert new.run("restore", URL, "--name", "desktop", typed=typed or "") == code
    out = capsys.readouterr().out
    assert out.startswith(f"{AS_DESKTOP}==> To restore\n    file .zprofile: new\n")
    assert out.endswith("==> Nothing was restored\n") is (code == 0)
    assert "nothing was changed" not in new.screen.getvalue()  # this Mac is set up by now
    assert not (new.user / ".zprofile").exists() and not new.home.draft.exists()
    assert new.run("status", "--json") == 0
    seen = json.loads(capsys.readouterr().out)
    assert (seen["machine"], seen["to_save"]) == ("desktop", [])
    assert [item["name"] for item in seen["waiting"]] == ["file .zprofile"]
    # So a save before the first restore takes nothing out of the folder
    assert new.run("save", "--no-confirm") == 0
    assert github.commits() == commits and github.files() == files
    assert new.run("restore", "--no-confirm") == 0
    assert (new.user / ".zprofile").read_text() == "export A=1\n"


def test_restore_with_a_url_needs_an_answer_or_no_confirm_before_it_does_anything(
    github: GitHub, new: Machine, capsys: Capture
) -> None:
    """Without that, a script would leave a Mac that is set up and has nothing restored."""
    for argv, typed in ((["--name", "desktop"], None), (["--name", "desktop", "--quiet"], "y\n"), ([], None)):
        assert new.run("restore", URL, *argv, typed=typed) == 1
        err = capsys.readouterr().err + new.screen.getvalue()
        assert 'stopped: "Restore this on this Mac?" needs an answer' in err and "or use --no-confirm\n" in err
        assert nothing_left(new, github.commits()) and "ran git" not in new.log()


THERE = ":\n  attic, never saved\n  desktop, last saved just now\n"


@pytest.mark.parametrize(
    ("argv", "error"),
    [
        ([], f"has several Macs. Say which one this is, with kitroll restore {URL} --name <one of them>"),
        (
            ["--name", "phone"],
            f"has no Mac called phone. To add this Mac as a new one, run kitroll add {URL}. These",
        ),
        (["--name="], "has no Mac called . To add"),
    ],
)
@pytest.mark.parametrize("typed", ["y\n", None])
def test_restore_with_a_url_says_which_macs_there_are_if_it_isnt_clear_which_one_this_is(
    typed: str | None, argv: list[str], error: str, github: GitHub, new: Machine, capsys: Capture
) -> None:
    github.edit("machines/attic/kitroll.toml", "")
    before = github.commits()
    assert new.run("restore", URL, *argv, *([] if typed else ["--no-confirm"]), typed=typed) == 1
    err = capsys.readouterr().err + new.screen.getvalue()
    assert f"kitroll: error: the settings repo {error}" in err and THERE in err and RESTORE_IT not in err
    assert nothing_left(new, before)


def test_restore_with_a_url_refuses_a_repo_without_macs(desktop: Machine, capsys: Capture) -> None:
    assert desktop.run("restore", URL, "--no-confirm") == 1
    err = capsys.readouterr().err
    assert f"the settings repo has no Macs in it yet. To add this one, run kitroll add {URL}\n" in err
    assert nothing_left(desktop)


def test_a_waiting_list_from_an_earlier_setup_doesnt_count_after_a_new_one(github: GitHub, new: Machine) -> None:
    """It would say that nothing waits, and the next save would empty the folder."""
    settings = f'[repo]\nurl = "{URL}"\n\n[machine]\nname = "desktop"\n'
    new.write(".kitroll/config.toml", settings)
    waiting.write(new.home.waiting, {})
    files = github.files()
    assert new.run("restore", URL, typed="n\n") == 0
    assert waiting.read(new.home.waiting) is None and new.home.config.read_text(encoding="utf-8") == settings
    assert new.run("save", "--no-confirm") == 0
    assert github.files() == files


def test_restore_with_a_url_goes_by_the_name_in_the_settings(github: GitHub, new: Machine, capsys: Capture) -> None:
    github.edit("machines/attic/kitroll.toml", "")
    new.write(".kitroll/config.toml", '[machine]\nname = "desktop"\n')
    assert new.run("restore", URL, "--no-confirm") == 0
    assert capsys.readouterr().out.startswith(AS_DESKTOP)
    text = new.home.config.read_text(encoding="utf-8")
    assert text == f'[machine]\nname = "desktop"\n\n[repo]\nurl = "{URL}"\n'


def test_restore_with_a_url_leaves_settings_that_say_something_else(new: Machine, capsys: Capture) -> None:
    text = '[machine]\nname = "laptop"\n'
    new.write(".kitroll/config.toml", text)
    waiting.write(new.home.waiting, {"file .vimrc": "no space left"})
    assert new.run("restore", URL, "--name", "desktop", "--no-confirm") == 1
    assert f"{new.home.config}: machine.name is set, to something else" in capsys.readouterr().err
    assert new.run("restore", URL, "--no-confirm") == 1  # also with only one Mac in the repo
    assert "has no Mac called laptop. " in capsys.readouterr().err
    assert new.home.config.read_text(encoding="utf-8") == text and waiting.read(new.home.waiting) is not None
    assert not new.home.repo.exists() and not new.home.draft.exists()


TOML = b"""# Mine, and kitroll keeps it as it is\r
files = [".zprofile", ".local/bin/tidy"]
skip = []
[app."com.example.player"]
download = "https://example.com/made-up-player\""""
MINUTES = "1357924"  # so long that nothing else in a log is the same


@pytest.fixture
def full(saved: Machine, capsys: Capture) -> Machine:
    """The desktop, with something of every part."""
    saved.write(".local/bin/tidy", "#!/bin/sh\n").chmod(0o755)
    (saved.folder / "kitroll.toml").write_bytes(TOML)
    saved.brew.here = ['cask "viewer"']
    saved.brew.knows(viewer=("Viewer", "com.example.viewer"))
    install(saved.applications, "Player", "com.example.player")
    saved.defaults.set("com.apple.dock", {"autohide": True, "tilesize": 45.25})
    profile = {"name": "Work", "CommandString": f"{saved.user}/made-up-command"}
    saved.defaults.set("com.apple.Terminal", {"Window Settings": {"Work": profile}})
    saved.system.set(system.POWER, f"AC Power:\n sleep {MINUTES}\n")
    assert saved.run("save", "--no-confirm") == 0
    capsys.readouterr()
    return saved


def test_restore_with_a_url_brings_back_something_of_every_part(
    github: GitHub, full: Machine, new: Machine, capsys: Capture
) -> None:
    commits, files = github.commits(), github.files()
    assert new.run("restore", URL, "--no-confirm") == 0
    out = capsys.readouterr().out
    assert out.endswith(left_to_you(2)) and MINUTES not in out
    assert (new.user / ".local/bin/tidy").stat().st_mode & 0o111 and new.brew.here == ['cask "viewer"']
    assert (new.user / ".zprofile").read_text() == "export A=1\n"
    assert new.defaults.here("com.apple.dock") == {"autohide": True, "tilesize": 45.25}
    work = new.defaults.here("com.apple.Terminal")["Window Settings"]["Work"]
    assert work["CommandString"] == f"{new.user}/made-up-command"
    # What is left to a person waits, and a save leaves it in the folder
    assert (waiting.read(new.home.waiting) or {}).keys() == {"app com.example.player", "system power_ac_sleep"}
    assert new.run("save", "--no-confirm") == 0
    assert github.commits() == commits and github.files() == files
    assert not any(value in new.log() for value in ("45.25", MINUTES, "autohide: on", "made-up-command", "export A"))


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
    assert saved.run("save", "--no-confirm") == 0
    assert capsys.readouterr().out == (
        "==> To save\n"
        "    kitroll.toml: changed\n"
        "    file .profile: under skip\n"
        "    file .vimrc: gone\n"
        "    file .zprofile: changed\n"
        "==> Saved desktop: 3 config files, kitroll.toml\n"
    )
    files = github.files("desktop")
    assert files.keys() == {"kitroll.toml", "checklist.toml", "files/.zprofile"}
    assert files["files/.zprofile"] == "export A=2\n"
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
    assert saved.run("save") == 1 and "or use --no-confirm" in capsys.readouterr().err
    assert saved.run("save", "--quiet", typed="y\n") == 1
    assert github.commits() == before and (saved.folder / "files/.zprofile").read_text() == "export A=1\n"


def test_save_with_quiet_says_nothing_if_all_is_well(github: GitHub, saved: Machine, capsys: Capture) -> None:
    saved.write(".zprofile", "changed")
    assert saved.run("save", "--no-confirm", "--quiet") == 0
    assert capsys.readouterr() == ("", "") and github.files("desktop")["files/.zprofile"] == "changed"


def test_a_secret_stops_a_save_before_anything_is_committed(github: GitHub, saved: Machine, capsys: Capture) -> None:
    before = github.commits()
    saved.write(".zprofile", f"export TOKEN={SECRET}\n")
    saved.keep(".zprofile", ".vimrc")
    assert saved.run("save", "--no-confirm") == 1
    out, err = capsys.readouterr()
    assert "gitleaks found what looks like a secret" in err and "machines/desktop/files/.zprofile:made-up:1" in err
    assert SECRET not in out + err + saved.log()
    assert github.commits() == before
    # The folder is as it was, or status would take the secret for something saved. The user's own edit stays
    assert (saved.folder / "files/.zprofile").read_text() == "export A=1\n"
    assert ".vimrc" in (saved.folder / "kitroll.toml").read_text()
    saved.write(".zprofile", "export A=2\n")
    assert saved.run("save", "--no-confirm") == 0
    assert github.files("desktop")["files/.zprofile"] == "export A=2\n"


def test_what_couldnt_be_pushed_goes_out_with_the_next_save(github: GitHub, saved: Machine, capsys: Capture) -> None:
    before = github.commits()
    saved.write(".zprofile", "changed")
    github.why_not_private = ["it is public"]
    assert saved.run("save", "--no-confirm") == 1
    assert "kitroll: error: it is public\n" in capsys.readouterr().err and github.commits() == before
    assert saved.run("save") == 0
    assert capsys.readouterr().out == "==> Nothing to save\n"
    assert github.files("desktop")["files/.zprofile"] == "changed"


def test_a_save_goes_by_the_kitroll_toml_on_github(github: GitHub, saved: Machine, capsys: Capture) -> None:
    saved.write(".vimrc", "set number\n")
    github.edit("machines/desktop/kitroll.toml", 'files = [".zprofile", ".vimrc"]\n')
    assert saved.run("save", "--no-confirm") == 0
    assert capsys.readouterr().out == "==> To save\n    file .vimrc: new\n==> Saved desktop: 1 config file\n"
    assert github.files("desktop")["files/.vimrc"] == "set number\n"
    # Edited here as well: kitroll doesn't choose
    github.edit("machines/desktop/kitroll.toml", 'files = [".zprofile"]\n')
    saved.keep(".zprofile", ".vimrc", ".profile")
    before = github.commits()
    assert saved.run("save", "--no-confirm") == 1
    assert "changed both on this Mac and on GitHub:\n  machines/desktop/kitroll.toml\n" in capsys.readouterr().err
    assert github.commits() == before and ".profile" in (saved.folder / "kitroll.toml").read_text()


@pytest.mark.parametrize(
    "argv",
    [
        ("add", URL, "--name", "desktop", "--no-confirm"),
        ("restore", URL, "--no-confirm"),  # its restore too, which is all that it changes here
        ("save", "--no-confirm"),
        ("restore", "--no-confirm"),
        ("compare", "attic", "--take", "file .zprofile"),
    ],
)
def test_two_kitrolls_never_change_something_at_once(
    argv: tuple[str, ...], request: pytest.FixtureRequest, desktop: Machine, monkeypatch: pytest.MonkeyPatch
) -> None:
    if URL not in argv:
        request.getfixturevalue("saved")
    if argv[0] != "add":
        desktop.github.edit("machines/attic/kitroll.toml", 'files = [".zprofile"]\n')
        desktop.github.edit("machines/attic/files/.zprofile", "the attic's")
    held = []

    def done() -> tuple[list[str], str]:
        return desktop.github.commits(), (desktop.user / ".zprofile").read_text()

    @contextmanager
    def hold(path: Path, waiting: Callable[[], None]) -> Iterator[None]:
        before = done()
        yield
        held.append((path, done() == before))

    monkeypatch.setattr("kitroll.commands.hold", hold)
    desktop.write(".zprofile", "changed")
    assert desktop.run(*argv) == 0
    assert held == [(desktop.home.lock, False)]  # what it did happened while it had the lock


def test_a_save_leaves_the_folders_of_other_macs(github: GitHub, saved: Machine) -> None:
    laptop = Machine(github, "laptop")
    assert laptop.run("add", URL, "--name", "laptop", "--no-confirm") == 0
    laptop.write(".zprofile", "the laptop's")
    laptop.keep(".zprofile")
    assert laptop.run("save", "--no-confirm") == 0
    assert github.files("desktop")["files/.zprofile"] == "export A=1\n"
    assert github.files("laptop")["files/.zprofile"] == "the laptop's"
    # The desktop doesn't have the laptop's commit yet
    of_laptop = github.files("laptop")
    saved.write(".zprofile", "export A=2\n")
    assert saved.run("save", "--no-confirm") == 0
    assert github.files("laptop") == of_laptop and github.files("desktop")["files/.zprofile"] == "export A=2\n"
    assert not (saved.user / ".vimrc").exists() and (saved.user / ".zprofile").read_text() == "export A=2\n"


def test_a_save_leaves_what_waits_and_says_so(github: GitHub, saved: Machine, capsys: Capture) -> None:
    """A new Mac takes over the folder of the old one, and is saved before its first restore."""
    new = Machine(github, "new")
    new.name = "desktop"
    new.folder = new.home.repo / "machines/desktop"
    new.take_over()
    assert new.run("save", "--no-confirm") == 0
    assert capsys.readouterr().out == "==> Waiting for a restore\n    file .zprofile\n==> Nothing to save\n"
    assert github.files("desktop")["files/.zprofile"] == "export A=1\n"
    waiting.write(new.home.waiting, {"file .zprofile": "no space left"})
    assert new.run("save", "--no-confirm") == 0
    assert "    file .zprofile: no space left\n" in capsys.readouterr().out
    # The same by hand. Then nothing waits, whether there is something else to save or not
    new.write(".zprofile", "export A=1\n")
    assert new.run("save", "--no-confirm") == 0
    assert waiting.read(new.home.waiting) == {}
    waiting.write(new.home.waiting, {"file .zprofile": "no space left"})
    new.write(".vimrc")
    new.keep(".zprofile", ".vimrc")
    assert new.run("save", "--no-confirm") == 0
    assert waiting.read(new.home.waiting) == {}


def test_an_unknown_line_in_kitroll_toml_is_an_error_that_names_it(saved: Machine, capsys: Capture) -> None:
    file = saved.folder / "kitroll.toml"
    file.write_text(f'fils = ["{SECRET}"]\n', encoding="utf-8")
    assert saved.run("save", "--no-confirm") == 1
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
    assert saved.run("save", "--no-confirm") == 1
    assert error in capsys.readouterr().err


@pytest.mark.parametrize("argv", [["save", "--no-confirm"], ["checklist"]], ids=lambda argv: argv[0])
def test_a_command_needs_a_mac_that_is_set_up(argv: list[str], desktop: Machine, capsys: Capture) -> None:
    assert desktop.run(*argv) == 1
    err = capsys.readouterr().err
    assert "this Mac isn't set up yet: run kitroll add <repo-url> to add it to the settings repo as a new one" in err
    assert "or kitroll restore <repo-url> to make it one that is in there\n" in err


# restore


def take_over(github: GitHub, name: str) -> Machine:
    """A clean Mac that takes over the desktop's folder."""
    mac = Machine(github, name)
    mac.name, mac.folder = "desktop", mac.home.repo / "machines/desktop"
    mac.take_over()
    return mac


def test_a_file_saved_from_one_home_comes_back_in_a_clean_one(github: GitHub, saved: Machine, capsys: Capture) -> None:
    new = take_over(github, "new")
    assert new.run("restore", typed="y\n") == 0
    assert (new.user / ".zprofile").read_text() == "export A=1\n"
    assert capsys.readouterr().out == (
        "==> To restore\n    file .zprofile: new\n==> Changing this Mac\n    ok file .zprofile\n"
    )
    assert new.screen.getvalue() == "Restore this on this Mac? [y/N] "
    assert waiting.read(new.home.waiting) == {} and not new.home.backup.exists()
    assert new.run("restore") == 0  # it asks nothing if there is nothing to restore
    assert capsys.readouterr().out == "==> Nothing to restore\n"
    assert new.run("save") == 0
    assert capsys.readouterr().out == "==> Nothing to save\n"


def test_restore_keeps_what_it_replaces_and_leaves_what_only_this_mac_has(
    github: GitHub, saved: Machine, capsys: Capture
) -> None:
    saved.write(".vimrc", "saved")
    saved.keep(".zprofile", ".vimrc", ".profile")
    assert saved.run("save", "--no-confirm") == 0
    saved.write(".zprofile", "mine")
    saved.write(".profile", "only here")
    (saved.user / ".vimrc").unlink()
    capsys.readouterr()
    commits = github.commits()
    assert saved.run("restore", "--no-confirm") == 0
    (backup,) = saved.home.backup.iterdir()
    assert capsys.readouterr().out == (
        "==> To restore\n"
        "    file .vimrc: new\n"
        "    file .zprofile: changed\n"
        "==> Only on this Mac, and not saved\n"
        "    file .profile\n"
        "==> Changing this Mac\n"
        "    ok file .vimrc\n"
        "    ok file .zprofile\n"
        f"==> What this replaced is in {backup}\n"
    )
    assert (saved.user / ".zprofile").read_text() == "export A=1\n" and (saved.user / ".vimrc").read_text() == "saved"
    assert (saved.user / ".profile").read_text() == "only here"
    assert [path.read_text() for path in backup.rglob("*") if path.is_file()] == ["mine"]
    assert (backup / "files/.zprofile").exists() and github.commits() == commits


def test_two_backups_in_one_second_are_both_kept(saved: Machine, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("kitroll.commands.time.strftime", lambda _: "20261223-200000")
    for text in ("one", "two"):
        saved.write(".zprofile", text)
        assert saved.run("restore", "--no-confirm") == 0
    backups = {path.name: (path / "files/.zprofile").read_text() for path in saved.home.backup.iterdir()}
    assert backups == {"20261223-200000": "one", "20261223-200000-2": "two"}


def test_restore_changes_nothing_without_a_yes(saved: Machine, capsys: Capture) -> None:
    saved.write(".zprofile", "mine")
    assert saved.run("restore", typed="n\n") == 0
    assert capsys.readouterr().out.endswith("==> Nothing was restored\n")
    assert saved.run("restore") == 1 and "or use --no-confirm" in capsys.readouterr().err
    assert (saved.user / ".zprofile").read_text() == "mine" and not saved.home.backup.exists()
    assert waiting.read(saved.home.waiting) == {}


def test_a_save_after_a_half_failed_restore_takes_nothing_out(github: GitHub, saved: Machine, capsys: Capture) -> None:
    saved.write(".config/tool", "saved")
    saved.keep(".zprofile", ".config/tool")
    assert saved.run("save", "--no-confirm") == 0
    before = github.files()
    new = take_over(github, "new")
    new.write(".config", "a file, where a folder has to be")
    capsys.readouterr()
    assert new.run("restore", "--no-confirm") == 1
    out, err = capsys.readouterr()
    assert (
        out.startswith("==> To restore\n")
        and "    ok file .zprofile\n==> Failed, and waiting for the next restore\n" in out
    )
    assert "    FAIL file .config/tool: it can't be written: " in out and err.startswith("kitroll: the log is ")
    assert new.run("save", "--no-confirm") == 0
    out = capsys.readouterr().out
    assert out.startswith("==> Waiting for a restore\n    file .config/tool: it can't be written: ")
    assert github.files() == before
    (new.user / ".config").unlink()
    assert new.run("restore", "--no-confirm") == 0
    assert (new.user / ".config/tool").read_text() == "saved" and waiting.read(new.home.waiting) == {}


def test_a_restore_gets_what_is_on_github(github: GitHub, saved: Machine) -> None:
    github.edit("machines/desktop/files/.zprofile", "export A=2\n")
    assert saved.run("restore", "--no-confirm") == 0
    assert (saved.user / ".zprofile").read_text() == "export A=2\n"


def test_a_restore_leaves_the_folders_of_other_macs(github: GitHub, saved: Machine) -> None:
    laptop = Machine(github, "laptop")
    assert laptop.run("add", URL, "--name", "laptop", "--no-confirm") == 0
    laptop.write(".zprofile", "the laptop's")
    laptop.keep(".zprofile")
    assert laptop.run("save", "--no-confirm") == 0
    before = github.files()
    laptop.write(".zprofile", "changed")
    saved.write(".zprofile", "changed")
    assert laptop.run("restore", "--no-confirm") == 0
    assert (laptop.user / ".zprofile").read_text() == "the laptop's"
    assert (saved.user / ".zprofile").read_text() == "changed" and github.files() == before


def test_restore_shows_no_time_so_that_a_password_question_stays_readable(
    saved: Machine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(progress, "DELAY_SECONDS", 0)
    saved.write(".zprofile", "changed")
    assert saved.run("restore", typed="y\n") == 0
    assert "\rkitroll: changing this Mac, which may ask for your password... \r" in saved.screen.getvalue()


# apps


def test_apps_saved_on_one_mac_are_installed_on_a_clean_one(github: GitHub, saved: Machine, capsys: Capture) -> None:
    saved.brew.here = ['brew "tool"', 'cask "viewer"', 'cask "broken-app"']
    assert saved.run("save", "--no-confirm") == 0
    assert capsys.readouterr().out == (
        "==> To save\n    brew tool: new\n    cask broken-app: new\n    cask viewer: new\n==> Saved desktop: 3 apps\n"
    )
    assert github.files("desktop")["Brewfile"] == 'brew "tool"\ncask "broken-app"\ncask "viewer"\n'

    new = take_over(github, "new")
    new.brew.here = ['brew "only-here"', 'brew "tool"']
    assert new.run("restore", "--no-confirm") == 1
    out = capsys.readouterr().out
    assert "==> Only on this Mac, and not saved\n    brew only-here\n" in out
    assert "    ok cask viewer\n==> Failed, and waiting for the next restore\n    FAIL cask broken-app: " in out
    assert new.brew.asked == ['cask "broken-app"', 'cask "viewer"']  # not what is there already
    assert new.brew.here == ['brew "only-here"', 'brew "tool"', 'cask "viewer"']
    # The one that failed stays in the repo, and nothing else is left to do
    assert new.run("save", "--no-confirm") == 0
    assert github.files("desktop")["Brewfile"] == ('brew "only-here"\nbrew "tool"\ncask "broken-app"\ncask "viewer"\n')
    capsys.readouterr()
    assert new.run("save") == 0
    assert capsys.readouterr().out.endswith("==> Nothing to save\n")


def test_an_app_that_was_removed_leaves_the_repo_with_the_next_save(
    github: GitHub, saved: Machine, capsys: Capture
) -> None:
    saved.brew.here = ['cask "viewer"', 'cask "editor"']
    assert saved.run("save", "--no-confirm") == 0
    saved.brew.here = ['cask "viewer"']
    assert saved.run("save", "--no-confirm") == 0
    assert "    cask editor: gone\n" in capsys.readouterr().out
    assert github.files("desktop")["Brewfile"] == 'cask "viewer"\n'
    saved.brew.here = []
    assert saved.run("save", "--no-confirm") == 0
    assert "Brewfile" not in github.files("desktop") and saved.brew.asked == []


def test_apps_installed_by_hand_come_from_homebrew_or_a_person_on_a_new_mac(
    github: GitHub, saved: Machine, capsys: Capture
) -> None:
    for name in ("Viewer", "Player"):
        install(saved.applications, name, f"com.example.{name.lower()}")
    saved.brew.knows(viewer=("Viewer", "com.example.viewer"))
    assert saved.run("save", "--no-confirm") == 0
    assert "    app com.example.player: new: Player\n    cask viewer: new\n" in capsys.readouterr().out
    assert saved.run("status") == 0
    assert "    !! app com.example.player: Homebrew doesn't have Player" in capsys.readouterr().out

    new = take_over(github, "new")
    assert new.run("restore", "--no-confirm") == 0
    out = capsys.readouterr().out
    assert out.endswith(left_to_you(1)) and new.brew.here == ['cask "viewer"']
    assert new.run("checklist") == 0
    step = "==> Step 1 of 1: download Player\n    from a page that kitroll.toml doesn't name\n"
    assert capsys.readouterr().out == step
    # It waits until somebody has done it, and a save leaves it in the repo until then
    assert new.run("save", "--no-confirm") == 0
    checklist = github.files("desktop")["checklist.toml"]
    assert checklist.startswith('[download]\n"com.example.player" = "Player"\n\n[system]\n')
    assert json.loads(new.home.waiting.read_text()).keys() == {"app com.example.player"}
    new.brew.knows(viewer=("Viewer", "com.example.viewer"))
    install(new.applications, "Player", "com.example.player")
    assert new.run("save", "--no-confirm") == 0
    assert json.loads(new.home.waiting.read_text()) == {}


# macOS settings


def left_to_you(steps: int) -> str:
    """How a restore ends if there are this many steps on the checklist."""
    return f"==> {steps} step{' is' if steps == 1 else 's are'} left to you: run kitroll checklist\n"


def needs_access(*names: str) -> str:
    """What a command says if these need Full Disk Access, in a terminal that isn't known."""
    return (
        "==> Full Disk Access\n"
        f"    !! skipped without Full Disk Access: {', '.join(names)}\n"
        "    !! to turn it on for the app that kitroll runs in, such as Terminal, open System Settings > Privacy & "
        "Security > Full Disk Access. Then quit that app and open it again\n"
        "    !! everything that runs in that app can then read your mail, messages and the like\n"
    )


def test_settings_that_were_changed_come_back_on_another_mac_and_their_values_are_only_on_the_screen(
    github: GitHub, saved: Machine, capsys: Capture
) -> None:
    shots = f"{saved.user}/made-up-shots"
    saved.defaults.set("com.apple.dock", {"autohide": True, "tilesize": 45.25, "orientation": "left"})
    saved.defaults.set("com.apple.screencapture", {"location": shots})
    saved.defaults.set("NSGlobalDomain", {"KeyRepeat": 2, "InitialKeyRepeat": 15})
    assert saved.run("save", "--no-confirm") == 0
    assert capsys.readouterr().out == (
        "==> To save\n"
        "    setting NSGlobalDomain InitialKeyRepeat: new: 15\n"
        "    setting NSGlobalDomain KeyRepeat: new: 2\n"
        "    setting com.apple.dock autohide: new: on\n"
        "    setting com.apple.dock orientation: new: left\n"
        "    setting com.apple.dock tilesize: new: 45.25\n"
        "    setting com.apple.screencapture location: new: ~/made-up-shots\n"
        "==> Saved desktop: 6 settings\n"
    )

    new = take_over(github, "new")
    new.defaults.set("com.apple.dock", {"orientation": "right", "magnification": True})
    new.defaults.set("NSGlobalDomain", {"KeyRepeat": 2})
    new.defaults.protect("com.apple.screencapture", sandboxed=False)
    assert new.run("restore", "--no-confirm") == 1
    (backup,) = new.home.backup.iterdir()
    out = capsys.readouterr().out
    assert out.startswith(
        "==> To restore\n"
        "    file .zprofile: new\n"
        "    setting NSGlobalDomain InitialKeyRepeat: new: 15\n"
        "    setting com.apple.dock autohide: new: on\n"
        "    setting com.apple.dock orientation: right -> left\n"
        "    setting com.apple.dock tilesize: new: 45.25\n"
        "    setting com.apple.screencapture location: new: ~/made-up-shots\n"
        "==> Only on this Mac, and not saved\n"
        "    setting com.apple.dock magnification\n"
        f"{needs_access('setting com.apple.screencapture')}"
        "==> Changing this Mac\n"
    )
    assert f"==> What this replaced is in {backup}\n==> Failed" in out
    assert "    FAIL setting com.apple.screencapture location: kitroll needs Full Disk Access to read it\n" in out
    # Once, at the end, and only for what was set now
    assert out.endswith(
        "==> Sign out and in again, for these to take effect\n    setting NSGlobalDomain InitialKeyRepeat\n"
        + left_to_you(2)  # Full Disk Access, and another restore
    )
    assert 'orientation = "right"' in (backup / "settings.toml").read_text()
    assert new.defaults.here("com.apple.dock") == {
        "autohide": True,
        "tilesize": 45.25,
        "orientation": "left",
        "magnification": True,
    }
    assert new.defaults.restarted == ["Dock"]

    # What failed waits, with the reason, and a save leaves it in the repo
    assert new.run("save", "--no-confirm") == 0 and new.run("status", "--json") == 0
    printed = capsys.readouterr().out
    assert "location = " in github.files("desktop")["settings.toml"]
    seen = json.loads(printed[printed.index("{") :])
    assert [item["name"] for item in seen["waiting"]] == ["setting com.apple.screencapture location"]
    assert "setting com.apple.screencapture" in [item["name"] for item in seen["not_saved"]]
    assert "Full Disk Access" in seen["waiting"][0]["why"] and seen["to_save"] == []
    new.defaults.unprotect("com.apple.screencapture")
    assert new.run("restore", "--no-confirm") == 0
    assert new.defaults.here("com.apple.screencapture") == {"location": f"{new.user}/made-up-shots"}
    assert new.defaults.restarted == ["Dock", "SystemUIServer"] and "Sign out" not in capsys.readouterr().out
    assert new.run("restore") == 0 and new.run("save") == 0
    assert capsys.readouterr().out == "==> Nothing to restore\n==> Nothing to save\n"

    hidden = new.log() + saved.log() + json.dumps(seen) + github.git("log", "--format=%B", "main")
    assert "    setting com.apple.dock orientation: ***\n" in hidden
    assert not any(value in hidden for value in ("made-up-shots", "right -> left", "new: on", "45.25", "new: 15"))


def test_a_whole_domain_or_one_setting_can_be_left_out(github: GitHub, saved: Machine, capsys: Capture) -> None:
    saved.defaults.set("com.apple.dock", {"autohide": True, "tilesize": 45})
    saved.defaults.set("com.apple.finder", {"ShowPathbar": True, "ShowStatusBar": True})
    assert saved.run("save", "--no-confirm") == 0
    saved.keep(".zprofile", skip=["setting com.apple.dock tilesize", "setting com.apple.finder"])
    capsys.readouterr()
    assert saved.run("save", "--no-confirm") == 0
    assert "    setting com.apple.finder ShowPathbar: under skip\n" in capsys.readouterr().out
    assert github.files("desktop")["settings.toml"] == (
        '["com.apple.dock"]\nautohide = true  # hide the Dock automatically\n'
    )


def test_what_is_in_a_nested_setting_is_only_on_the_screen(github: GitHub, saved: Machine, capsys: Capture) -> None:
    profile = {"name": "Work", "CommandString": f"{saved.user}/made-up-command"}
    saved.defaults.set("com.apple.Terminal", {"Window Settings": {"Work": profile}})
    saved.defaults.set("com.apple.dock", {"persistent-apps": [tile(f"{saved.user}/Applications/Made-up.app", 70)]})
    assert saved.run("save", "--no-confirm") == 0
    assert capsys.readouterr().out == (
        "==> To save\n"
        "    setting com.apple.Terminal Window Settings Work: new\n"
        "    setting com.apple.dock persistent-apps: new\n"
        "==> Saved desktop: 2 settings\n"
    )
    assert "data/com.apple.Terminal/Window Settings.plist" in github.files("desktop")

    new = take_over(github, "new")
    new.defaults.set("com.apple.Terminal", {"Window Settings": {"Work": {"name": "Work"}}})
    assert new.run("restore", "--no-confirm") == 1
    out = capsys.readouterr().out
    assert "    setting com.apple.Terminal Window Settings Work: changed\n" in out
    assert "    FAIL setting com.apple.dock persistent-apps: some of the apps aren't on this Mac" in out
    assert "Made-up" in out
    # The profile that was here is in the backup
    (backup,) = new.home.backup.iterdir()
    replaced = from_xml((backup / "data/com.apple.Terminal/Window Settings.plist").read_bytes())
    assert replaced == {"Work": {"name": "Work"}}
    there = new.defaults.here("com.apple.Terminal")["Window Settings"]["Work"]
    assert there == profile | {"CommandString": f"{new.user}/made-up-command"}
    assert new.run("status", "--json") == 0
    hidden = new.log() + saved.log() + capsys.readouterr().out + github.git("log", "--format=%B", "main")
    assert "setting com.apple.dock persistent-apps" in hidden
    assert "made-up-command" not in hidden and "Made-up" not in hidden


# settings that need an administrator


def test_a_setting_that_needs_an_administrator_is_left_to_a_person_and_its_value_is_only_on_the_screen(
    github: GitHub, saved: Machine, capsys: Capture
) -> None:
    minutes = "1357924"  # so long that nothing else in a log is the same
    saved.system.set(system.POWER, f"AC Power:\n sleep {minutes}\n")
    assert saved.run("save", "--no-confirm") == 0
    new = take_over(github, "new")
    new.system.set(system.POWER, "AC Power:\n sleep 1\n")
    new.system.set(system.SERVICES, system.services())
    steps = {
        "system power_ac_sleep": "run sudo pmset -c sleep with this value (minutes until the Mac sleeps: 0 is never)",
        "system remote_login": "set Remote Login in System Settings > General > Sharing",
    }
    sleep, login = (f"    {name}: {step}: " for name, step in steps.items())
    capsys.readouterr()
    assert new.run("restore", "--no-confirm") == 0
    assert capsys.readouterr().out.endswith(f"    ok file .zprofile\n{left_to_you(2)}")
    assert new.run("checklist") == 0  # which has the values, as status does
    out = capsys.readouterr().out
    assert f": 0 is never): {minutes}\n" in out and "Sharing: on\n" in out
    for command in ("status", "save"):
        assert new.run(command) == 0
        assert f"==> Waiting for a restore\n{sleep}{minutes}\n{login}on\n" in capsys.readouterr().out
    assert new.run("status", "--json") == 0
    printed = capsys.readouterr().out
    assert json.loads(printed)["waiting"] == [{"name": name, "why": step} for name, step in steps.items()]
    # Once somebody has done it, nothing waits, and nothing is left to save
    new.system.set(system.POWER, f"AC Power:\n sleep {minutes}\n")
    new.system.set(system.SERVICES, system.services('"com.openssh.sshd" => enabled'))
    assert new.run("save") == 0
    assert capsys.readouterr().out == "==> Nothing to save\n" and waiting.read(new.home.waiting) == {}
    # Changed on purpose, it is saved, and back at its default, it goes
    new.system.set(system.POWER, "AC Power:\n sleep 2468013\n")
    new.system.set(system.SERVICES, system.services('"com.openssh.sshd" => disabled'))
    assert new.run("save", "--no-confirm") == 0
    assert capsys.readouterr().out == (
        f"==> To save\n    system power_ac_sleep: {minutes} -> 2468013\n    system remote_login: gone\n"
        "==> Saved desktop: 2 system settings\n"
    )
    hidden = new.log() + saved.log() + printed + github.git("log", "--format=%B", "main")
    assert f"{sleep}***\n" in hidden and f"{login}***\n" in hidden
    assert not any(value in hidden for value in (minutes, "2468013", f"{login}on"))


# compare


def at_defaults(mac: Machine) -> None:
    """Nobody changed what needs an administrator on this Mac."""
    mac.system.set(system.SERVICES, system.services())
    mac.system.set(system.POWER, "AC Power:\n sleep 1\n")


@pytest.fixture
def laptop(github: GitHub, full: Machine, capsys: Capture) -> Machine:
    """A second Mac with a folder of its own, next to the desktop's, which has something of every part."""
    mac = Machine(github, "laptop")
    at_defaults(mac)
    assert mac.run("add", URL, "--name", "laptop", "--no-confirm") == 0
    mac.write(".zprofile", "the laptop's\n")
    mac.keep(".zprofile")
    mac.brew.here = ['cask "editor"']
    mac.defaults.set("com.apple.dock", {"tilesize": 32.75})
    assert mac.run("save", "--no-confirm") == 0
    capsys.readouterr()
    return mac


def tree(github: GitHub, mac: str) -> str:
    """git's list of a Mac's folder: the name of each file, its bytes as a hash, and whether it can be run."""
    return github.git("ls-tree", "-r", f"main:machines/{mac}")


def state(mac: Machine) -> tuple[object, ...]:
    """All that a compare could change: the repo, the Mac, its waiting list and its backups."""
    files = {path: path.read_bytes() for path in mac.user.rglob("*") if path.is_file() and ".kitroll" not in path.parts}
    waits = waiting.read(mac.home.waiting)
    return mac.github.commits(), mac.github.files(), files, waits, mac.home.backup.exists()


TO_TAKE = "Which of these do you want to take? [numbers such as 3 5-8, or Return for none] "


def test_compare_without_a_name_lists_the_macs(github: GitHub, laptop: Machine, capsys: Capture) -> None:
    github.edit("machines/attic/kitroll.toml", "")
    before = state(laptop)
    assert laptop.run("compare", typed="") == 0
    assert capsys.readouterr().out == (
        "==> Macs in the settings repo\n"
        "    attic, never saved\n"
        "    desktop, last saved just now\n"
        "    laptop (this Mac), last saved just now\n"
    )
    assert laptop.screen.getvalue() == "" and state(laptop) == before


def test_what_is_taken_is_on_this_mac_and_in_its_folder(
    github: GitHub, full: Machine, laptop: Machine, capsys: Capture
) -> None:
    desktops, commits = tree(github, "desktop"), github.commits()
    laptop.keep(".zprofile", ".local/bin/tidy")  # not saved yet
    names = ("setting com.apple.dock tilesize", "cask viewer", "file .local/bin/tidy", "file .zprofile")
    take = [option for name in names for option in ("--take", name)]
    assert laptop.run("compare", "desktop", *take) == 0  # nobody is there to answer
    (backup,) = laptop.home.backup.iterdir()
    assert capsys.readouterr() == (
        "==> desktop, last saved just now\n"
        "==> 2 config files\n"
        "     1  file .local/bin/tidy: new\n"
        "     2  file .zprofile: changed\n"
        "==> 2 apps\n"
        "     3  app com.example.player: new: Player\n"
        "     4  cask viewer: new\n"
        "==> 3 settings\n"
        "     5  setting com.apple.Terminal Window Settings Work: new\n"
        "     6  setting com.apple.dock: all 2\n"
        "     7    setting com.apple.dock autohide: new: on\n"
        "     8    setting com.apple.dock tilesize: 32.75 -> 45.25\n"
        "==> 2 system settings\n"
        f"     9  system power_ac_sleep: new: {MINUTES}\n"
        "    10  system remote_login: new: on\n"
        "==> On this Mac, and not on desktop\n"
        "    cask editor\n"
        "==> Saved laptop: taken from desktop, 2 config files, 1 app, 1 setting, kitroll.toml\n"
        "==> Changing this Mac\n"
        "    ok file .local/bin/tidy\n"
        "    ok file .zprofile\n"
        "    ok cask viewer\n"
        "    ok setting com.apple.dock tilesize\n"
        f"==> What this replaced is in {backup}\n",
        "",
    )
    # On this Mac, with what it replaced in the backup, and nothing else
    assert (laptop.user / ".zprofile").read_text() == "export A=1\n"
    assert (laptop.user / ".local/bin/tidy").stat().st_mode & 0o111
    assert laptop.brew.here == ['cask "editor"', 'cask "viewer"'] and laptop.brew.asked == ['cask "viewer"']
    assert laptop.defaults.here("com.apple.dock") == {"tilesize": 45.25}
    assert (backup / "files/.zprofile").read_text() == "the laptop's\n"
    assert "32.75" in (backup / "settings.toml").read_text() and not (backup / "Brewfile").exists()
    # In its folder, and the other one is as it was
    files = github.files("laptop")
    assert files["files/.zprofile"] == "export A=1\n" and "tilesize = 45.25" in files["settings.toml"]
    assert files["Brewfile"] == 'cask "editor"\ncask "viewer"\n' and "autohide" not in files["settings.toml"]
    assert '".local/bin/tidy"' in files["kitroll.toml"] and "checklist.toml" not in files
    assert tree(github, "desktop") == desktops
    assert github.commits()[1:] == commits
    assert github.git("log", "-1", "--format=%an%n%B", "main").rstrip("\n") == (
        "laptop\nlaptop: taken from desktop, 2 config files, 1 app, 1 setting, kitroll.toml\n\n"
        "kitroll.toml: changed\nfile .local/bin/tidy: new\nfile .zprofile: changed\ncask viewer: new\n"
        "setting com.apple.dock tilesize: changed"
    )
    # Nothing is left to do for it
    assert waiting.read(laptop.home.waiting) == {}
    assert laptop.run("save") == 0 and laptop.run("restore") == 0
    assert capsys.readouterr().out == "==> Nothing to save\n==> Nothing to restore\n"
    assert laptop.run("compare", "desktop") == 0
    out = capsys.readouterr().out
    assert "    4    setting" not in out and "setting com.apple.dock autohide: new: on\n" in out
    assert not any(name in out for name in names)
    hidden = laptop.log() + github.git("log", "--format=%B", "main")
    assert "     8    setting com.apple.dock tilesize: ***\n" in hidden
    assert not any(value in hidden for value in ("45.25", "32.75", MINUTES, "autohide: new: on", "export A"))


def test_compare_asks_what_to_take_and_the_answer_is_the_go_ahead(
    github: GitHub, laptop: Machine, capsys: Capture
) -> None:
    before = state(laptop)
    assert laptop.run("compare", "desktop", typed="\n") == 0
    out = capsys.readouterr().out
    assert "    5  setting com.apple.dock: all 2\n" in out and out.endswith("==> Nothing was taken\n")
    assert laptop.screen.getvalue() == TO_TAKE and state(laptop) == before
    # Answers that don't fit first, and then an app and all of the Dock
    assert laptop.run("compare", "desktop", typed="the Dock\n3 99\n3 5\n") == 0
    assert laptop.screen.getvalue() == TO_TAKE * 3
    assert "==> Saved laptop: taken from desktop, 1 app, 2 settings\n" in capsys.readouterr().out
    assert laptop.brew.here == ['cask "editor"', 'cask "viewer"']
    assert laptop.defaults.here("com.apple.dock") == {"autohide": True, "tilesize": 45.25}
    assert (laptop.user / ".zprofile").read_text() == "the laptop's\n"


def test_a_group_can_be_taken_by_its_name(laptop: Machine) -> None:
    assert laptop.run("compare", "--take", "setting com.apple.dock", "desktop") == 0
    assert laptop.defaults.here("com.apple.dock") == {"autohide": True, "tilesize": 45.25}
    assert laptop.brew.asked == [] and laptop.defaults.here("com.apple.Terminal") == {}


def test_a_group_that_is_only_taken_as_a_whole_is_one_line_and_one_item_can_be_taken_by_its_name(
    github: GitHub, laptop: Machine, capsys: Capture, monkeypatch: pytest.MonkeyPatch
) -> None:
    shelf = Shelf({"thing viewer zoom": "1"})
    shelf.whole = True
    monkeypatch.setattr(all_parts, "PARTS", (*all_parts.PARTS, lambda _: shelf))
    things = {"thing viewer color": "red", "thing viewer size": "4", "thing viewer zoom": "2"}
    github.edit("machines/desktop/thing.json", json.dumps(things))
    assert laptop.run("compare", "desktop", "--take", "thing viewer size") == 0
    assert "  thing viewer: 3 things\n" in capsys.readouterr().out
    assert shelf.mac == {"thing viewer zoom": "1", "thing viewer size": "4"}
    # What is left of it, by its number
    assert laptop.run("compare", "desktop", typed="\n") == 0
    out = capsys.readouterr().out
    (line,) = (line for line in out.splitlines() if "thing viewer" in line)
    number, _, text = line.strip().partition("  ")
    assert text == "thing viewer: 2 things"
    assert laptop.run("compare", "desktop", typed=f"{number}\n") == 0
    assert shelf.mac == things and json.loads(github.files("laptop")["thing.json"]) == things


def test_without_somebody_to_ask_compare_only_shows_what_differs(laptop: Machine, capsys: Capture) -> None:
    before = state(laptop)
    assert laptop.run("compare", "desktop") == 0
    out, err = capsys.readouterr()
    assert "    3  cask viewer: new\n" in out and out.endswith("==> Nothing was taken\n") and err == ""
    assert laptop.run("compare", "desktop", "--quiet", typed="1\n") == 0
    assert capsys.readouterr() == ("", "") and laptop.screen.getvalue() == "" and state(laptop) == before
    # At a terminal, Ctrl+D is no answer
    assert laptop.run("compare", "desktop", typed="") == 1
    assert "or use --take ITEM\n" in laptop.screen.getvalue() and state(laptop) == before


@pytest.mark.parametrize(
    ("argv", "error"),
    [
        (["phone"], "the settings repo has no Mac called phone, only desktop, laptop"),
        (["laptop"], "laptop is this Mac: kitroll status shows what differs between it and its folder"),
        (["desktop", "--take", "cask viwer"], "nothing was taken: desktop has nothing called cask viwer in its folder"),
        (["desktop", "--take", "cask editor"], "desktop has nothing called cask editor in"),  # only this Mac has it
        (["desktop", "--take", ""], "desktop has nothing called  in"),  # as the group of what is in none
        (["desktop", "--take", "system remote_login"], "system remote_login is under skip in {file}"),
        (["desktop", "--take", "setting com.apple.dock"], "setting com.apple.dock is under skip in {file}"),
        (["desktop", "--take", "setting com.apple.dock tilesize"], "com.apple.dock tilesize is under skip in {file}"),
        (
            ["desktop", "--take", "file .local/bin/tidy"],
            'for file .local/bin/tidy, first edit {file}: add ".local/bin/tidy" to files',
        ),
    ],
)
def test_what_cant_be_taken_is_an_error_before_anything_changes(
    argv: list[str], error: str, laptop: Machine, capsys: Capture
) -> None:
    laptop.keep(".zprofile", skip=["system remote_login", "setting com.apple.dock"])
    before = state(laptop)
    assert laptop.run("compare", argv[0], "--take", "cask viewer", *argv[1:]) == 1
    assert error.format(file=laptop.folder / "kitroll.toml") in capsys.readouterr().err
    assert state(laptop) == before


def test_there_is_nothing_to_do_for_what_this_mac_has_already(github: GitHub, laptop: Machine, capsys: Capture) -> None:
    laptop.brew.here = ['cask "editor"', 'cask "viewer"']  # and its folder doesn't have the viewer yet
    before = state(laptop)
    assert laptop.run("compare", "desktop", "--take", "cask viewer") == 0
    assert capsys.readouterr().out.endswith("==> Nothing to take\n") and state(laptop) == before
    assert laptop.run("compare", "desktop", "--take", "cask viewer", "--take", "file .zprofile") == 0
    assert "==> Saved laptop: taken from desktop, 1 config file\n" in capsys.readouterr().out
    assert github.files("laptop")["Brewfile"] == 'cask "editor"\n' and laptop.brew.asked == []
    # The same as another Mac in everything
    attic = 'files = [".zprofile"]\n'
    github.edit("machines/attic/kitroll.toml", attic)
    github.edit("machines/attic/files/.zprofile", "export A=1\n")
    assert laptop.run("compare", "attic", typed="") == 0
    out = capsys.readouterr().out
    assert out.startswith("==> attic, never saved\n==> On this Mac, and not on attic\n")
    assert out.endswith("==> Nothing to take\n") and laptop.screen.getvalue() == ""


def test_what_needs_a_line_or_is_skipped_or_only_here_has_no_number(
    github: GitHub, laptop: Machine, capsys: Capture
) -> None:
    laptop.write(".vimrc", "only here")
    laptop.write(".local/bin/tidy", "not listed, and another one")
    laptop.keep(".zprofile", ".vimrc", skip=["setting com.apple.dock", "cask viewer", "cask editor"])
    assert laptop.run("compare", "desktop", typed="1 6\n1\n") == 0
    out = capsys.readouterr().out
    file = laptop.folder / "kitroll.toml"
    assert (
        f"    5  system remote_login: new: on\n==> To take these, first edit {file}\n"
        '    file .local/bin/tidy: add ".local/bin/tidy" to files\n'
        "==> On this Mac, and not on desktop\n    file .vimrc\n==> Saved " in out
    )
    assert not any(name in out for name in ("dock", "viewer", "editor"))
    assert laptop.screen.getvalue() == TO_TAKE * 2
    assert "files/.vimrc" not in github.files("laptop")
    assert (laptop.user / ".local/bin/tidy").read_text() == "not listed, and another one"


def test_what_else_differs_or_waits_stays_as_it_is(github: GitHub, laptop: Machine, capsys: Capture) -> None:
    """Also with a third Mac, which nobody compared with."""
    github.edit("machines/attic/kitroll.toml", "")
    laptop.brew.here = ['cask "editor"', 'cask "broken-app"']
    assert laptop.run("save", "--no-confirm") == 0
    laptop.brew.here = ['cask "editor"']
    assert laptop.run("restore", "--no-confirm") == 1  # so this one waits
    waits = waiting.read(laptop.home.waiting)
    assert waits == {"cask broken-app": "Homebrew didn't install it"}
    laptop.write(".zprofile", "not saved yet\n")
    laptop.brew.here = []
    others = {name: text for name, text in github.files().items() if not name.startswith("machines/laptop/")}
    assert laptop.run("compare", "desktop", "--take", "setting com.apple.dock tilesize") == 0
    assert waiting.read(laptop.home.waiting) == waits and laptop.brew.asked == ['cask "broken-app"']
    assert (laptop.user / ".zprofile").read_text() == "not saved yet\n"
    files = github.files("laptop")
    assert files["files/.zprofile"] == "the laptop's\n" and "tilesize = 45.25" in files["settings.toml"]
    assert files["Brewfile"] == 'cask "broken-app"\ncask "editor"\n'
    assert others.items() <= github.files().items()
    capsys.readouterr()
    assert laptop.run("status", "--json") == 0
    seen = json.loads(capsys.readouterr().out)
    assert seen["to_save"] == [
        {"name": "file .zprofile", "change": "changed"},
        {"name": "cask editor", "change": "gone"},
    ]


def test_what_the_folder_has_already_is_only_restored(github: GitHub, laptop: Machine, capsys: Capture) -> None:
    assert laptop.run("compare", "desktop", "--take", "file .zprofile") == 0
    laptop.write(".zprofile", "changed since\n")
    commits = github.commits()
    capsys.readouterr()
    assert laptop.run("compare", "desktop", "--take", "file .zprofile") == 0
    out = capsys.readouterr().out
    assert "Saved" not in out and "==> Changing this Mac\n    ok file .zprofile\n" in out
    assert github.commits() == commits and (laptop.user / ".zprofile").read_text() == "export A=1\n"


def test_what_fails_or_is_left_to_a_person_waits_after_a_compare(
    github: GitHub, full: Machine, laptop: Machine, capsys: Capture
) -> None:
    full.brew.here = ['cask "broken-app"', 'cask "viewer"']
    assert full.run("save", "--no-confirm") == 0
    capsys.readouterr()
    login = "set Remote Login in System Settings > General > Sharing"
    assert laptop.run("compare", "desktop", "--take", "system remote_login") == 0
    assert capsys.readouterr().out.endswith(f"==> Saved laptop: taken from desktop, 1 system setting\n{left_to_you(1)}")
    assert waiting.read(laptop.home.waiting) == {"system remote_login": login}
    assert laptop.run("compare", "desktop", "--take", "cask broken-app", "--take", "cask viewer") == 1
    out = capsys.readouterr().out
    assert "    ok cask viewer\n==> Failed, and waiting for the next restore\n    FAIL cask broken-app: " in out
    assert out.endswith(left_to_you(2))  # what was left before too, and another restore
    assert waiting.read(laptop.home.waiting) == {
        "cask broken-app": "Homebrew didn't install it",
        "system remote_login": login,
    }
    # So a save leaves both in the folder
    files = github.files("laptop")
    assert files["Brewfile"] == 'cask "broken-app"\ncask "editor"\ncask "viewer"\n'
    assert laptop.run("save", "--no-confirm") == 0 and github.files("laptop") == files
    assert f"    system remote_login: {login}: ***\n" in laptop.log()


def test_a_part_that_cant_be_read_is_left_alone_by_a_compare(
    github: GitHub, laptop: Machine, capsys: Capture, monkeypatch: pytest.MonkeyPatch
) -> None:
    shelf = Shelf({"thing a": "x"})
    monkeypatch.setattr(all_parts, "PARTS", (*all_parts.PARTS, lambda _: shelf))
    github.edit("machines/desktop/thing.json", '{"thing b": "x"}')
    shelf.unreadable = KitrollError("no answer", unlogged=f":\n{SECRET}")
    before = state(laptop)
    assert laptop.run("compare", "desktop", "--take", "cask viewer", "--take", "thing b") == 1
    out, err = capsys.readouterr()
    assert f"    FAIL things were left alone: no answer: {SECRET}\n" in out and "thing b" not in out
    assert f"nothing was taken: kitroll can't tell whether this Mac has thing b: no answer:\n{SECRET}\n" in err
    assert state(laptop) == before
    # The others go on
    assert laptop.run("compare", "desktop", "--take", "cask viewer") == 1
    assert "    ok cask viewer\n" in capsys.readouterr().out and SECRET not in laptop.log()
    assert waiting.read(laptop.home.waiting) == {} and "thing.json" not in github.files("laptop")


def test_a_part_that_cant_be_read_any_more_after_the_answer_fails_and_waits(
    github: GitHub, laptop: Machine, capsys: Capture, monkeypatch: pytest.MonkeyPatch
) -> None:
    shelf = Shelf({})
    monkeypatch.setattr(all_parts, "PARTS", (*all_parts.PARTS, lambda _: shelf))
    github.edit("machines/desktop/thing.json", '{"thing b": "x"}')
    push = SettingsRepo.push

    def push_and_break(repo: SettingsRepo, mac: str) -> None:
        push(repo, mac)
        shelf.unreadable = KitrollError("no answer")

    monkeypatch.setattr(SettingsRepo, "push", push_and_break)
    assert laptop.run("compare", "desktop", "--take", "thing b") == 1
    assert capsys.readouterr().out.endswith("thing\n    FAIL things were left alone: no answer\n")
    assert waiting.read(laptop.home.waiting) == {"thing b": "taken from desktop, and not on this Mac yet"}


def test_a_secret_stops_a_compare_and_nothing_waits_for_it(github: GitHub, laptop: Machine, capsys: Capture) -> None:
    github.edit("machines/desktop/files/.zprofile", f"export TOKEN={SECRET}\n")
    laptop.write(".zprofile", "not saved yet\n")
    waits = {"cask made-up": "why"}
    waiting.write(laptop.home.waiting, waits)
    before = state(laptop)
    assert laptop.run("compare", "desktop", "--take", "file .zprofile") == 1
    out, err = capsys.readouterr()
    assert (
        "  machines/laptop/files/.zprofile:made-up:1\n"
        "It comes from desktop. Take it out there and save that Mac, or don't take it. If it is no secret, add that "
        "line to .gitleaksignore in the settings repo, and commit and push it: one for desktop doesn't count for "
        "laptop. Then run this again\n"
    ) in err
    assert SECRET not in out + err + laptop.log()
    assert state(laptop) == before and waiting.read(laptop.home.waiting) == waits
    # So this Mac's own change is still one to save, and no restore undoes it as something that waits
    assert laptop.run("status", "--json") == 0
    seen = json.loads(capsys.readouterr().out)
    assert seen["to_save"] == [{"name": "file .zprofile", "change": "changed"}] and seen["waiting"] == []
    # It can also be in this Mac's own kitroll.toml, which goes into the same commit
    laptop.keep(".zprofile", skip=[SECRET])
    assert laptop.run("compare", "desktop", "--take", "cask viewer") == 1
    assert "kitroll.toml:made-up:1\nWhat isn't in kitroll.toml comes from desktop. Take" in capsys.readouterr().err


def test_what_is_taken_waits_before_the_folder_has_it(laptop: Machine, monkeypatch: pytest.MonkeyPatch) -> None:
    """As when the power goes, and nothing after it runs."""
    seen = []
    store = ConfigFiles.store

    def look_first(part: ConfigFiles, folder: Path, items: Sequence[Item]) -> None:
        seen.append((folder, waiting.read(laptop.home.waiting)))
        store(part, folder, items)

    monkeypatch.setattr(ConfigFiles, "store", look_first)
    assert laptop.run("compare", "desktop", "--take", "file .zprofile") == 0
    assert seen[0] == (laptop.folder, {"file .zprofile": "taken from desktop, and not on this Mac yet"})


def test_a_save_after_a_compare_that_was_stopped_takes_nothing_out(
    github: GitHub, laptop: Machine, capsys: Capture, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With Ctrl+C after the folder has it, and before this Mac does."""

    def stop(*_: object, **__: object) -> None:
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(commands, "_restore", stop)
        assert laptop.run("compare", "desktop", "--take", "cask viewer") == cli.STOPPED
    files = github.files("laptop")
    assert files["Brewfile"] == 'cask "editor"\ncask "viewer"\n' and laptop.brew.asked == []
    capsys.readouterr()
    assert laptop.run("save", "--no-confirm") == 0
    assert capsys.readouterr().out == (
        "==> Waiting for a restore\n    cask viewer: taken from desktop, and not on this Mac yet\n==> Nothing to save\n"
    )
    assert github.files("laptop") == files
    assert laptop.run("restore", "--no-confirm") == 0 and laptop.brew.here == ['cask "editor"', 'cask "viewer"']


def test_what_was_taken_waits_when_the_push_fails(github: GitHub, laptop: Machine, capsys: Capture) -> None:
    commits = github.commits()
    github.why_not_private = ["it is public"]
    assert laptop.run("compare", "desktop", "--take", "cask viewer") == 1
    assert "kitroll: error: it is public\n" in capsys.readouterr().err
    assert github.commits() == commits and laptop.brew.asked == []
    assert waiting.read(laptop.home.waiting) == {"cask viewer": "taken from desktop, and not on this Mac yet"}
    # A save pushes it and leaves it in the folder, and a restore gets it
    assert laptop.run("save", "--no-confirm") == 0
    assert github.files("laptop")["Brewfile"] == 'cask "editor"\ncask "viewer"\n'
    assert laptop.run("restore", "--no-confirm") == 0 and laptop.brew.here == ['cask "editor"', 'cask "viewer"']


@pytest.mark.parametrize("pushed", [True, False])
def test_on_a_mac_that_never_restored_everything_else_still_waits_after_a_compare(
    pushed: bool, github: GitHub, laptop: Machine, new: Machine
) -> None:
    """It has no waiting list, and one with only what was taken would let the next save empty its folder."""
    new.name = "laptop"
    at_defaults(new)
    new.take_over()
    new.write(".zprofile", "its own\n")
    assert waiting.read(new.home.waiting) is None
    before = github.files("laptop")
    github.why_not_private = [] if pushed else ["it is public"]
    assert new.run("compare", "desktop", "--take", "cask viewer") == (0 if pushed else 1)
    waits = {"file .zprofile": "", "cask editor": "", "setting com.apple.dock tilesize": ""}
    assert waiting.read(new.home.waiting) == (waits if pushed else None)
    assert new.run("save", "--no-confirm") == 0
    files = github.files("laptop")
    assert files.pop("Brewfile") == 'cask "editor"\ncask "viewer"\n'
    assert before.pop("Brewfile") == 'cask "editor"\n' and files == before
    assert (new.user / ".zprofile").read_text() == "its own\n"


# checklist

PAGE = "https://example.com/made-up-player"
OWN = "Enter the made-up-license"
PANES = "x-apple.systempreferences:com.apple."
ASK = " [Return opens it, n is the next step, q stops] "
STEPS = (
    f"==> Step 1 of 6: download Player\n    from {PAGE}\n",
    "==> Step 2 of 6: set the firewall and set Block all incoming connections\n"
    "    set the firewall in System Settings > Network > Firewall: on\n"
    "    set Block all incoming connections in System Settings > Network > Firewall > Options: on\n",
    "==> Step 3 of 6: run sudo pmset -c sleep\n"
    f"    with this value (minutes until the Mac sleeps: 0 is never): {MINUTES}\n",
    "==> Step 4 of 6: set Remote Login\n    in System Settings > General > Sharing: on\n"
    "    then close it with Done: until then, no other pane opens\n",
    f"==> Step 5 of 6: {OWN}\n",
    "==> Step 6 of 6: Clone your repos,\n        and \\x1b[8mbuild them\n",
)
QUESTIONS = (
    f"Open this page?{ASK}",
    f"Open System Settings?{ASK}",
    "Go on? [Return or n is the next step, q stops] ",
    f"Open System Settings?{ASK}",
    *["Go on? [Return or n is the next step, q stops] "] * 2,
)


@pytest.fixture
def to_do(github: GitHub, saved: Machine, capsys: Capture) -> Machine:
    """A Mac that nobody has done anything for by hand yet."""
    github.edit(
        "machines/desktop/checklist.toml",
        '[download]\n"com.example.player" = "Player"\n\n'
        f"[system]\nfirewall = true\nfirewall_block_all = true\npower_ac_sleep = {MINUTES}\nremote_login = true\n",
    )
    github.edit(
        "machines/desktop/kitroll.toml",
        f'files = [".zprofile"]\nsteps = ["{OWN}", "", "Clone your repos,\\nand \\u001b[8mbuild them"]\n'
        f'[app."com.example.player"]\ndownload = "{PAGE}"\n',
    )
    new = take_over(github, "new")
    at_defaults(new)
    assert new.run("restore", "--no-confirm") == 0
    capsys.readouterr()
    return new


def test_the_checklist_goes_through_the_steps_and_opens_what_the_user_wants(to_do: Machine) -> None:
    assert to_do.run("checklist", typed="\nn\n\n\n\n\n", all_on_screen=True) == 0
    assert to_do.screen.getvalue() == "".join(step + question for step, question in zip(STEPS, QUESTIONS, strict=True))
    assert to_do.desktop.opened == [PAGE, f"{PANES}Sharing-Settings.extension?Services_RemoteLogin"]
    # Not the values, and nothing of what the user wrote
    log = to_do.log()
    assert not any(text in log for text in (MINUTES, OWN, "Clone your repos", "build them"))
    assert "==> Step 5 of 6: ***\n" in log and "Sharing: ***\n" in log


@pytest.mark.parametrize(("typed", "steps"), [("n\n" * 6, 6), ("n\nq\n\n", 2), ("n\nx\n", 2), ("", 1)])
def test_the_checklist_opens_nothing_before_return_is_pressed(typed: str, steps: int, to_do: Machine) -> None:
    """The last two end with Ctrl+D."""
    assert to_do.run("checklist", typed=typed, all_on_screen=True) == 0
    assert to_do.screen.getvalue().count("==> Step ") == steps and to_do.desktop.opened == []


@pytest.mark.parametrize("why", ["nobody is there", "the steps go to a file", "--quiet"])
def test_without_a_terminal_the_checklist_is_printed_and_nothing_is_asked(
    why: str, to_do: Machine, capsys: Capture
) -> None:
    quiet = why == "--quiet"
    argv, typed = ["checklist", *(["--quiet"] if quiet else [])], None if why == "nobody is there" else "\n\n\n"
    assert to_do.run(*argv, typed=typed, all_on_screen=quiet) == 0
    assert capsys.readouterr() == ("" if quiet else "".join(STEPS), "")
    assert to_do.screen.getvalue() == "" and to_do.desktop.opened == []


def test_the_checklist_changes_nothing_and_needs_no_network(github: GitHub, to_do: Machine) -> None:
    def all_files() -> dict[Path, bytes]:
        paths = [path for path in to_do.user.rglob("*") if path.is_file() and "logs" not in path.parts]
        return {path: path.read_bytes() for path in paths}

    before, repo = (all_files(), state(to_do)), github.path.rename(github.tmp_path / "away.git")
    assert to_do.run("checklist", typed="\n" * 6, all_on_screen=True) == 0
    assert "==> Step 6 of 6" in to_do.screen.getvalue() and len(to_do.desktop.opened) == 3
    repo.rename(github.path)
    assert (all_files(), state(to_do)) == before


def test_a_step_that_doesnt_open_can_be_done_by_hand_and_the_list_goes_on(to_do: Machine) -> None:
    to_do.desktop.fails = True
    assert to_do.run("checklist", typed="\nn\nq\n", all_on_screen=True) == 0
    why = f"it didn't open, so do this step by hand: open -u {PAGE} failed (exit 1): made-up-output"
    assert f"{STEPS[0]}{QUESTIONS[0]}    !! {why}\n{STEPS[1]}" in to_do.screen.getvalue()
    assert f"open -u {PAGE} failed (exit 1): ***\n" in to_do.log() and "made-up-output" not in to_do.log()


def test_a_download_that_isnt_a_web_page_is_shown_and_not_opened(github: GitHub, to_do: Machine) -> None:
    path = to_do.home.repo / "machines/desktop/kitroll.toml"
    path.write_text(path.read_text().replace(PAGE, "/Applications/Viewer.app"))
    assert to_do.run("checklist", typed="\nq\n", all_on_screen=True) == 0
    shown = to_do.screen.getvalue()
    assert shown.startswith("==> Step 1 of 6: download Player\n    from /Applications/Viewer.app\nGo on? ")
    assert to_do.desktop.opened == []


def test_a_step_that_is_done_or_under_skip_isnt_on_the_checklist(
    github: GitHub, to_do: Machine, capsys: Capture
) -> None:
    to_do.system.set(system.FIREWALL, "Firewall is enabled. (State = 1)\n")
    to_do.brew.knows(viewer=("Viewer", "com.example.viewer"))
    install(to_do.applications, "Player", "com.example.player")
    path = to_do.home.repo / "machines/desktop/kitroll.toml"
    text = path.read_text()
    path.write_text(f'skip = ["system power_ac_sleep"]\n{text}')
    assert to_do.run("checklist") == 0
    todos = [line for line in capsys.readouterr().out.splitlines() if line.startswith("==> ")]
    assert todos == [
        "==> Step 1 of 4: set Block all incoming connections",
        "==> Step 2 of 4: set Remote Login",
        f"==> Step 3 of 4: {OWN}",
        "==> Step 4 of 4: Clone your repos,",
    ]
    to_do.system.set(system.FIREWALL, "Firewall is enabled. (State = 2)\n")
    to_do.system.set(system.SERVICES, system.services('"com.openssh.sshd" => enabled'))
    path.write_text(f'skip = ["system power_ac_sleep"]\n{text.partition("steps")[0]}')
    for typed in (None, ""):
        assert to_do.run("checklist", typed=typed) == 0
        assert capsys.readouterr().out == "==> Nothing is left to you\n"


def test_what_cant_be_read_is_said_and_stays_on_the_checklist(to_do: Machine, capsys: Capture) -> None:
    """Nothing shows whether it is done."""
    install(to_do.applications, "Viewer", "com.example.viewer")
    assert to_do.run("checklist") == 1
    problem, steps = capsys.readouterr().out.split("\n", 1)
    assert problem.startswith("    FAIL apps were left alone: Homebrew has no list of its casks") and steps == "".join(
        STEPS
    )
    assert to_do.run("checklist", "--quiet") == 1
    assert capsys.readouterr().out == f"{problem}\n"


def test_the_checklist_says_what_needs_full_disk_access_before_the_first_step(
    guarded: Machine, capsys: Capture
) -> None:
    """This Mac had those settings, so nothing waits for the access."""
    at_defaults(guarded)
    assert guarded.run("checklist") == 0
    assert capsys.readouterr().out.startswith(f"{NEED_ACCESS}==> Step 1 of 2: run sudo pmset -c sleep\n")


# status


def test_status_says_what_differs_waits_and_isnt_saved(github: GitHub, saved: Machine, capsys: Capture) -> None:
    (saved.user / ".gitconfig").rename(saved.user / "gitconfig")
    assert saved.run("status") == 0  # without a way to the settings repo
    assert capsys.readouterr().out == "==> desktop, last saved just now\n    ok this Mac and its folder are the same\n"
    saved.write(".zprofile", "changed")
    saved.write(".gitconfig", "[user]\n")  # and no way to the settings repo
    saved.write(".vimrc", "x")
    saved.keep(".zprofile", ".zprofle", skip=["file .vimrc"])
    before = {path: path.read_bytes() for path in saved.user.rglob("*") if path.is_file() and "logs" not in path.parts}
    assert saved.run("status") == 0
    assert capsys.readouterr().out == (
        "==> desktop, last saved just now\n"
        "==> To save\n"
        "    kitroll.toml: changed\n"
        "    file .zprofile: changed\n"
        "==> Seen, not saved\n"
        "    !! file .zprofle: it is under files in kitroll.toml, and isn't on this Mac\n"
        "    !! file .gitconfig: to keep it, add it to files in kitroll.toml\n"
    )
    after = {path: path.read_bytes() for path in saved.user.rglob("*") if path.is_file() and "logs" not in path.parts}
    assert after == before
    assert saved.run("status", "--json") == 0
    seen = json.loads(capsys.readouterr().out)
    assert seen.pop("last_saved").startswith("20")
    assert seen == {
        "machine": "desktop",
        "pushed": True,
        "to_save": [
            {"name": "kitroll.toml", "change": "changed"},
            {"name": "file .zprofile", "change": "changed"},
        ],
        "waiting": [],
        "not_saved": [
            {"name": "file .zprofle", "advice": "it is under files in kitroll.toml, and isn't on this Mac"},
            {"name": "file .gitconfig", "advice": "to keep it, add it to files in kitroll.toml"},
        ],
    }


def test_status_on_a_mac_that_never_restored(github: GitHub, saved: Machine, capsys: Capture) -> None:
    new = take_over(github, "new")
    assert new.run("status") == 0
    assert "==> Waiting for a restore\n    file .zprofile\n" in capsys.readouterr().out
    assert new.run("status", "--json") == 0
    assert json.loads(capsys.readouterr().out)["waiting"] == [{"name": "file .zprofile", "why": ""}]
    assert waiting.read(new.home.waiting) is None


def test_status_says_that_a_save_wasnt_pushed(github: GitHub, saved: Machine, capsys: Capture) -> None:
    saved.write(".zprofile", "changed")
    github.why_not_private = ["it is public"]
    assert saved.run("save", "--no-confirm") == 1
    capsys.readouterr()
    assert saved.run("status") == 0
    assert "    !! the last save wasn't pushed: the next one pushes it\n" in capsys.readouterr().out
    assert saved.run("status", "--json") == 0 and json.loads(capsys.readouterr().out)["pushed"] is False


@pytest.mark.parametrize(
    ("seconds", "said"),
    [(59, "just now"), (60, "1 minute ago"), (7199, "1 hour ago"), (7200, "2 hours ago"), (2 * 86400, "2 days ago")],
)
def test_how_long_ago_it_was(seconds: int, said: str) -> None:
    assert commands._ago(timedelta(seconds=seconds)) == said


# The settings of apps

VIEWER, EDITOR = "com.example.viewer", "com.example.editor"
CLOSE = "==> Close these first, or their settings will wait\n"


def test_status_names_an_app_without_settings_until_it_is_under_skip(saved: Machine, capsys: Capture) -> None:
    install(saved.applications, "Viewer", VIEWER)
    saved.brew.here = ['cask "viewer"']
    saved.brew.knows(viewer=("Viewer", VIEWER, "~/Library/Caches/Viewer", "~/.viewer"))
    saved.write(".viewer/settings.json", "made-up-value")
    saved.keep(".zprofile", skip=["file .gitconfig"])
    assert saved.run("save", "--no-confirm") == 0
    capsys.readouterr()
    advice = "no settings of Viewer found. Look for a config file in ~/.viewer"
    assert saved.run("status") == 0
    assert capsys.readouterr().out == (
        "==> desktop, last saved just now\n"
        "    ok this Mac and its folder are the same\n"
        "==> Seen, not saved\n"
        f"    !! setting {VIEWER}: {advice}\n"
    )
    assert saved.run("status", "--json") == 0
    assert json.loads(capsys.readouterr().out)["not_saved"] == [{"name": f"setting {VIEWER}", "advice": advice}]
    saved.keep(".zprofile", skip=["file .gitconfig", f"setting {VIEWER}"])
    assert saved.run("status", "--json") == 0
    assert json.loads(capsys.readouterr().out)["not_saved"] == []


def with_apps(mac: Machine, **settings: dict[str, object]) -> Machine:
    """Put an app with these settings on a Mac for each name, as its cask does."""
    mac.brew.here = [f'cask "{name}"' for name in settings]
    mac.brew.knows(viewer=("Viewer", VIEWER), editor=("Editor", EDITOR))
    for name, chosen in settings.items():
        if not (mac.applications / f"{name.capitalize()}.app").exists():
            install(mac.applications, name.capitalize(), f"com.example.{name}")
        mac.defaults.set(f"com.example.{name}", chosen)
    return mac


@pytest.fixture
def many(saved: Machine, capsys: Capture) -> Machine:
    """A Mac that has saved an app with many settings, and one with a single one."""
    with_apps(saved, viewer={f"option {number}": "made-up-value" for number in range(200)}, editor={"theme": "dark"})
    assert saved.run("save", "--no-confirm") == 0
    return saved


def test_what_of_an_app_is_saved_is_listed_by_name_and_what_leaves_is_one_line(
    github: GitHub, many: Machine, capsys: Capture
) -> None:
    out = capsys.readouterr().out
    assert out.count(f"    setting {VIEWER} option ") == 200
    assert f"    setting {VIEWER} option 17: new: made-up-value\n" in out
    assert out.endswith("==> Saved desktop: 2 apps, 201 app settings\n")
    commits = github.commits()
    for command in ("save", "restore"):
        assert many.run(command) == 0
    assert capsys.readouterr().out == "==> Nothing to save\n==> Nothing to restore\n" and github.commits() == commits

    many.defaults.set(VIEWER, {"option 1": "made-up-value", "option 2": "x" * 9, "option 3": "made up " * 20})
    many.defaults.set(EDITOR, {})
    assert many.run("status") == 0
    assert capsys.readouterr().out.partition("==> To save\n")[2].partition("==>")[0] == (
        f"    setting {EDITOR} theme: gone\n"
        f"    setting {VIEWER}: 197 app settings: gone\n"
        f"    setting {VIEWER} option 2: made-up-value -> xxxxxxxxx\n"
        f"    setting {VIEWER} option 3: changed\n"
    )
    many.keep(".zprofile", skip=[f"setting {VIEWER}"])
    assert many.run("save", "--no-confirm") == 0
    assert f"    setting {VIEWER}: 200 app settings: under skip\n" in capsys.readouterr().out
    assert "settings.toml" not in github.files("desktop")
    hidden = many.log() + github.git("log", "--format=%B", "main")
    assert f"setting {VIEWER} option 17: new" in hidden and "made-up-value" not in hidden


@pytest.fixture
def busy(github: GitHub, many: Machine, capsys: Capture) -> Machine:
    """A Mac that is set up as the same one again, with both apps, and only one of them runs."""
    mac = with_apps(take_over(github, "new"), viewer={}, editor={})
    mac.desktop.running.append(mac.applications / "Viewer.app")
    capsys.readouterr()
    return mac


@pytest.mark.parametrize("options", [[], ["--no-confirm"], ["--no-confirm", "--quiet"]])
def test_a_restore_names_each_app_to_close_before_it_asks(options: list[str], busy: Machine, capsys: Capture) -> None:
    assert busy.run("restore", *options, typed=None if options else "y\n") == 1
    named = "    !! Viewer is running\n"  # and the line about the checklist is no problem, so not with --quiet
    wait = f"    FAIL setting {VIEWER}: 200 app settings: Viewer is running: close it, and restore again\n"
    assert capsys.readouterr().out == (
        named + wait
        if "--quiet" in options
        else "==> To restore\n"
        "    file .zprofile: new\n"
        f"    setting {EDITOR} theme: new: dark\n"
        f"    setting {VIEWER}: 200 app settings\n"
        f"{CLOSE}{named}"
        "==> Changing this Mac\n"
        "    ok file .zprofile\n"
        f"    ok setting {EDITOR} theme\n"
        f"==> Failed, and waiting for the next restore\n{wait}{left_to_you(2)}"
    )
    assert busy.defaults.here(EDITOR) == {"theme": "dark"} and busy.defaults.here(VIEWER) == {}
    assert len(waiting.read(busy.home.waiting) or ()) == 200 and "made-up-value" not in busy.log()


def test_whoever_closes_an_app_before_the_answer_gets_its_settings(
    busy: Machine, many: Machine, monkeypatch: pytest.MonkeyPatch, capsys: Capture
) -> None:
    def close_first(*_: object) -> bool:
        assert capsys.readouterr().out.endswith(f"{CLOSE}    !! Viewer is running\n")
        busy.desktop.running.clear()
        return True

    monkeypatch.setattr(Asker, "yes", close_first)
    assert busy.run("restore") == 0
    assert busy.defaults.here(VIEWER) == many.defaults.here(VIEWER) and waiting.read(busy.home.waiting) == {}


def test_an_app_that_its_installer_starts_waits_for_the_next_restore(
    github: GitHub, many: Machine, monkeypatch: pytest.MonkeyPatch, capsys: Capture
) -> None:
    new = with_apps(take_over(github, "new"), editor={})
    run = Brew.run

    def install_and_start(brew: Brew, args: Sequence[str], **options: Any) -> Completed:
        if args[1:] == INSTALL:
            new.desktop.running.append(install(new.applications, "Viewer", VIEWER))
        return run(brew, args, **options)

    monkeypatch.setattr(Brew, "run", install_and_start)
    capsys.readouterr()
    assert new.run("restore", "--no-confirm") == 1
    out = capsys.readouterr().out
    assert CLOSE not in out and "    ok cask viewer\n" in out and new.defaults.here(VIEWER) == {}
    assert out.endswith(f"200 app settings: Viewer is running: close it, and restore again\n{left_to_you(2)}")
    new.desktop.running.clear()
    assert new.run("restore", "--no-confirm") == 0 and new.defaults.here(VIEWER) == many.defaults.here(VIEWER)


def test_an_app_that_isnt_installed_is_one_line_and_its_settings_wait(
    github: GitHub, many: Machine, capsys: Capture
) -> None:
    new = take_over(github, "new")
    with_apps(new, editor={"theme": "dark"})
    new.brew.here = ['cask "editor"', 'cask "viewer"']
    capsys.readouterr()
    assert new.run("restore", "--no-confirm") == 1
    line = f"setting {VIEWER}: 200 app settings: the app isn't on this Mac"
    assert capsys.readouterr().out.endswith(f"==> Failed, and waiting for the next restore\n    FAIL {line}\n")
    assert new.run("status") == 0 and new.run("save", "--no-confirm") == 0
    assert f"==> Waiting for a restore\n    {line}\n" in capsys.readouterr().out
    assert len(waiting.read(new.home.waiting) or ()) == 200 and "option 17" in github.files("desktop")["settings.toml"]


def test_a_compare_names_the_apps_to_close_and_lists_an_app_in_one_line(
    github: GitHub, many: Machine, capsys: Capture
) -> None:
    laptop = Machine(github, "laptop")
    at_defaults(laptop)
    chosen: dict[str, object] = {"theme": "light"}
    with_apps(laptop, viewer={"width": 1, "height": 2}, editor=chosen)
    assert laptop.run("add", URL, "--name", "laptop", "--no-confirm") == 0
    laptop.desktop.running += [laptop.applications / f"{name}.app" for name in ("Viewer", "Editor")]
    capsys.readouterr()

    # Without somebody to ask, nothing is taken, so nothing has to be closed
    assert laptop.run("compare", "desktop") == 0
    out = capsys.readouterr().out
    assert f"  setting {EDITOR} theme: light -> dark\n" in out and f"  setting {VIEWER}: 200 app settings\n" in out
    assert f"==> On this Mac, and not on desktop\n    setting {VIEWER}: 2 app settings\n" in out
    assert CLOSE not in out

    number = next(line.split()[0] for line in out.splitlines() if f"  setting {EDITOR} theme" in line)
    assert laptop.run("compare", "desktop", typed=f"{number}\n") == 1
    out = capsys.readouterr().out
    assert f"{CLOSE}    !! Editor is running\n    !! Viewer is running\n==> Saved laptop: taken" in out
    assert laptop.defaults.here(EDITOR) == {"theme": "light"}
    assert waiting.read(laptop.home.waiting) == {
        f"setting {EDITOR} theme": "Editor is running: close it, and restore again"
    }

    assert laptop.run("compare", "desktop", "--take", f"setting {VIEWER}") == 1
    out = capsys.readouterr().out
    assert f"{CLOSE}    !! Viewer is running\n" in out and out.count("!!") == 1
    laptop.desktop.running.clear()
    assert laptop.run("restore", "--no-confirm") == 0
    assert f"    ok setting {VIEWER}: 200 app settings\n" in capsys.readouterr().out
    assert laptop.defaults.here(VIEWER) == many.defaults.here(VIEWER) | {"width": 1, "height": 2}


# Full Disk Access

TEXTEDIT, ACCESSIBILITY = "com.apple.TextEdit", "com.apple.universalaccess"
READ = "kitroll needs Full Disk Access to read it"


@pytest.fixture
def guarded(github: GitHub, saved: Machine, capsys: Capture) -> Machine:
    """A Mac with settings in the repo that macOS doesn't let kitroll read any more, and a changed config file."""
    with_apps(saved, viewer={"theme": "dark"})
    saved.defaults.set(TEXTEDIT, {"RichText": False})
    saved.defaults.set(ACCESSIBILITY, {"reduceMotion": True})
    assert saved.run("save", "--no-confirm") == 0
    for domain in (TEXTEDIT, VIEWER):
        saved.defaults.protect(domain)
    saved.write(".zprofile", "changed\n")
    capsys.readouterr()
    return saved


NEED_ACCESS = needs_access(f"setting {TEXTEDIT}", f"setting {VIEWER}")
WAITING = f"==> Waiting for a restore\n    setting {TEXTEDIT} RichText: {READ}\n    setting {VIEWER} theme: {READ}\n"


def test_a_save_says_once_what_needs_full_disk_access_and_saves_the_rest(
    github: GitHub, guarded: Machine, capsys: Capture
) -> None:
    before = github.files("desktop")["settings.toml"]
    assert guarded.run("save", "--no-confirm") == 0
    assert capsys.readouterr().out == (
        f"==> To save\n    file .zprofile: changed\n{WAITING}{NEED_ACCESS}==> Saved desktop: 1 config file\n"
    )
    files = github.files("desktop")
    assert files["files/.zprofile"] == "changed\n" and files["settings.toml"] == before
    assert guarded.run("save", "--quiet") == 0
    assert capsys.readouterr().out == NEED_ACCESS.partition("\n")[2]


def test_a_restore_says_once_what_needs_full_disk_access_and_restores_the_rest(
    guarded: Machine, capsys: Capture
) -> None:
    guarded.defaults.set(ACCESSIBILITY, {})
    guarded.defaults.protect_from_changes(ACCESSIBILITY)  # it can be read all the same
    assert guarded.run("restore", "--no-confirm") == 1
    out = capsys.readouterr().out
    names = [f"setting {domain}" for domain in (TEXTEDIT, ACCESSIBILITY, VIEWER)]
    assert out.count("Privacy & Security") == 1 and f"{needs_access(*names)}==> Changing this Mac\n" in out
    assert out.endswith(
        "==> Failed, and waiting for the next restore\n"
        f"    FAIL setting {TEXTEDIT} RichText: {READ}\n"
        f"    FAIL setting {ACCESSIBILITY} reduceMotion: kitroll needs Full Disk Access to change it\n"
        f"    FAIL setting {VIEWER} theme: {READ}\n" + left_to_you(2)
    )
    assert (guarded.user / ".zprofile").read_text() == "export A=1\n"
    # It waits from here on, so the other commands count it too
    assert guarded.run("status") == 0 and needs_access(*names) in capsys.readouterr().out


def test_status_names_what_needs_full_disk_access_only_in_that_message(guarded: Machine, capsys: Capture) -> None:
    guarded.write(".vimrc")
    assert guarded.run("status") == 0
    assert capsys.readouterr().out == (
        "==> desktop, last saved just now\n"
        f"==> To save\n    file .zprofile: changed\n{WAITING}{NEED_ACCESS}"
        "==> Seen, not saved\n"
        "    !! file .gitconfig: to keep it, add it to files in kitroll.toml\n"
        "    !! file .vimrc: to keep it, add it to files in kitroll.toml\n"
    )
    # Scripts get the advice with each name
    assert guarded.run("status", "--json") == 0
    out = capsys.readouterr().out
    how = NEED_ACCESS.splitlines()[2].removeprefix("    !! ")
    assert json.loads(out)["not_saved"][2:] == [
        {"name": f"setting {domain}", "advice": f"{READ}: {how}"} for domain in (TEXTEDIT, VIEWER)
    ]
    # And what is left out on purpose needs nothing
    guarded.keep(".zprofile", skip=[f"setting {TEXTEDIT}", f"setting {VIEWER}"])
    assert guarded.run("status") == 0 and "Full Disk Access" not in capsys.readouterr().out


@pytest.mark.parametrize(
    "argv",
    [["add", URL, "--name", "other"], ["restore", URL], ["save"], ["restore"], ["compare", "laptop"]],
    ids=lambda argv: argv[0],
)
def test_what_needs_full_disk_access_is_said_before_any_question(
    argv: list[str], github: GitHub, guarded: Machine, capsys: Capture
) -> None:
    mac = guarded
    if URL in argv:
        mac = with_apps(Machine(github, "new"), viewer={})
        for domain in (TEXTEDIT, VIEWER):
            mac.defaults.protect(domain)
    elif argv[0] == "compare":
        laptop = Machine(github, "laptop")
        laptop.defaults.set("com.apple.dock", {"autohide": True})
        assert laptop.run("add", URL, "--name", "laptop", "--no-confirm") == 0
    capsys.readouterr()
    # Nobody answers the first question, and an editor that doesn't start is where add stops
    assert mac.run(*argv, typed="", editor="exit 127;") == 1
    assert capsys.readouterr().out.count(NEED_ACCESS) == 1


def test_a_compare_looks_twice_and_says_once_what_needs_full_disk_access(
    github: GitHub, guarded: Machine, capsys: Capture
) -> None:
    laptop = Machine(github, "laptop")
    assert laptop.run("add", URL, "--name", "laptop", "--no-confirm") == 0
    laptop.defaults.protect(TEXTEDIT)
    laptop.defaults.set(ACCESSIBILITY, {})
    laptop.defaults.protect_from_changes(ACCESSIBILITY)
    capsys.readouterr()
    # Only what is taken counts of what can be read and not changed
    assert laptop.run("compare", "desktop", "--take", f"setting {TEXTEDIT}") == 1
    out = capsys.readouterr().out
    assert out.count("==> Full Disk Access") == 1 and needs_access(f"setting {TEXTEDIT}") in out
    assert out.endswith(f"    FAIL setting {TEXTEDIT} RichText: {READ}\n{left_to_you(2)}")
    assert laptop.run("compare", "desktop") == 0
    assert needs_access(f"setting {TEXTEDIT}", f"setting {ACCESSIBILITY}") in capsys.readouterr().out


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
    assert saved.run("save", "--no-confirm") == 0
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
    assert saved.run("save", "--no-confirm") == 1
    out = capsys.readouterr().out
    assert f"    FAIL settings were left alone: no answer: {SECRET}\n" in out and SECRET not in saved.log()
    assert github.files("desktop")["files/.zprofile"] == "changed"
    assert json.loads(github.files("desktop")["setting.json"]) == {
        "setting dock size": "64",
        "setting dock color": "red",
    }
    assert saved.run("status", "--json") == 1
    out, err = capsys.readouterr()
    assert out == "" and "kitroll: error: no answer" in err


def test_a_made_up_part_is_restored_and_what_is_left_to_a_person_is_said(
    shelf: Shelf, github: GitHub, saved: Machine, capsys: Capture
) -> None:
    shelf.mac = {"setting dock size": "45", "setting dock color": "blue"}
    shelf.steps = {"setting dock color": "choose the color in System Settings"}
    assert saved.run("restore", "--no-confirm") == 0
    out = capsys.readouterr().out
    (backup,) = saved.home.backup.iterdir()
    assert out == (
        "==> To restore\n    setting dock size: 45 -> 64\n==> Changing this Mac\n    ok setting dock size\n"
        f"==> What this replaced is in {backup}\n{left_to_you(1)}"
    )
    assert saved.run("status") == 0
    line = "    setting dock color: choose the color in System Settings: "
    assert f"{line}red\n" in capsys.readouterr().out and f"{line}***\n" in saved.log()
    assert shelf.mac == {"setting dock size": "64", "setting dock color": "blue"} and "45 -> 64" not in saved.log()
    assert json.loads((backup / "setting.json").read_text()) == {"setting dock size": "45"}
    assert backup.stat().st_mode & 0o777 == 0o700
    # It waits until the Mac has it, so a save leaves it in the folder
    assert waiting.read(saved.home.waiting) == shelf.steps
    assert saved.run("save", "--no-confirm") == 0
    assert json.loads(github.files("desktop")["setting.json"])["setting dock color"] == "red"
    shelf.mac["setting dock color"] = "red"
    assert saved.run("restore", "--no-confirm") == 0 and waiting.read(saved.home.waiting) == {}


def test_a_folder_that_cant_be_written_is_put_back(
    shelf: Shelf, saved: Machine, capsys: Capture, monkeypatch: pytest.MonkeyPatch
) -> None:
    def store(*_: object) -> None:
        raise OSError("no space left")

    monkeypatch.setattr(shelf, "store", store)
    shelf.mac = {"setting dock size": "45"}
    saved.write(".zprofile", "changed")
    assert saved.run("save", "--no-confirm") == 1
    assert "kitroll: error: no space left\n" in capsys.readouterr().err
    # Or the next command would take the half of it that was written for something saved
    assert (saved.folder / "files/.zprofile").read_text() == "export A=1\n"


def test_what_is_left_to_a_person_waits_when_there_is_nothing_else_to_restore(
    shelf: Shelf, github: GitHub, saved: Machine, capsys: Capture
) -> None:
    del shelf.mac["setting dock color"]
    shelf.steps = {"setting dock color": "choose the color in System Settings"}
    assert saved.run("restore") == 0
    assert capsys.readouterr().out == f"==> Nothing to restore\n{left_to_you(1)}"
    assert waiting.read(saved.home.waiting) == shelf.steps


def test_a_group_that_is_one_line_fails_if_a_part_of_it_does(shelf: Shelf, saved: Machine, capsys: Capture) -> None:
    shelf.mac, shelf.whole = {f"setting viewer {name}": "x" for name in "abc"}, True
    assert saved.run("save", "--no-confirm") == 0
    shelf.mac, shelf.failing = {}, {"setting viewer b": "it is stuck"}
    capsys.readouterr()
    assert saved.run("restore", "--no-confirm") == 1
    out = capsys.readouterr().out
    assert out.endswith(
        "==> Failed, and waiting for the next restore\n    FAIL setting viewer: 3 settings: it is stuck\n"
    )
    assert "ok setting" not in out and waiting.read(saved.home.waiting) == {"setting viewer b": "it is stuck"}


def test_a_part_is_asked_what_to_close_only_for_what_it_gets(shelf: Shelf, saved: Machine, capsys: Capture) -> None:
    shelf.mac = {"setting dock vase": "blue", "setting dock color": "red"}
    assert saved.run("save", "--no-confirm") == 0
    shelf.mac = {"setting dock vase": "red", "setting dock color": "red"}
    capsys.readouterr()
    assert saved.run("restore", "--no-confirm") == 0
    assert f"{CLOSE}    !! setting dock vase: its box is open\n==> Changing this Mac" in capsys.readouterr().out
    assert shelf.wanted == ["setting dock vase"]


# The commands in kitroll.toml

RUN = "Run these on this Mac, now and from then on? [y/N] "
VASE: dict[str, Commands] = {
    "setting dock size": [("save", "print\n==> \x1b[2K made-up-word"), ("restore", "put it back")]
}
SHOWN = (
    "    !! setting dock size: save: print\n"
    "        ==> \\x1b[2K made-up-word\n"
    "    !! setting dock size: restore: put it back\n"
)
HOW = "To approve them, run kitroll save or kitroll restore at a terminal, or with --approve-commands"
NOT_RUN = f"    !! not approved, so not run: setting dock size. {HOW}\n"


@pytest.fixture
def runs(shelf: Shelf, saved: Machine, capsys: Capture) -> Shelf:
    """A made-up part that runs commands from kitroll.toml, on a Mac that was never asked about them."""
    assert saved.run("save", "--no-confirm") == 0
    shelf.runs = VASE
    capsys.readouterr()
    return shelf


@pytest.mark.parametrize("command", ["save", "restore"])
def test_commands_are_shown_in_full_and_asked_about_once_before_kitroll_looks_at_the_mac(
    command: str, saved: Machine, runs: Shelf, capsys: Capture
) -> None:
    runs.unreadable = KitrollError("no answer")  # so what comes after the question starts with that
    assert saved.run(command, typed="y\n") == 1
    out = capsys.readouterr().out
    assert out.startswith(f"==> New or changed commands in kitroll.toml\n{SHOWN}")
    assert out.index("no answer") > len(SHOWN) and saved.screen.getvalue().startswith(RUN)
    assert "not approved" not in out
    assert saved.run(command, typed="") == 1
    assert "commands" not in capsys.readouterr().out and RUN not in saved.screen.getvalue()
    # One that changed is new again
    runs.runs = VASE | {"setting dock size": [*VASE["setting dock size"][:1], ("restore", "drop it")]}
    assert saved.run(command, typed="n\n") == 1
    out = capsys.readouterr().out
    assert "    !! setting dock size: restore: drop it\n" in out and NOT_RUN in out
    assert "setting dock size: save: ***\n" in saved.log()
    assert "made-up-word" not in saved.log() and "drop it" not in saved.log()


@pytest.mark.parametrize(
    ("options", "typed", "shown"),
    [
        ([], "n\nn\n", True),
        ([], None, False),  # nobody is there to ask
        (["--quiet"], "y\n", False),
        (["--no-confirm"], None, False),  # which is about the list, and isn't a yes to a command
        (["--no-confirm"], "y\ny\n", False),
        (["--no-confirm", "--quiet"], None, False),
    ],
)
@pytest.mark.parametrize("command", ["save", "restore"])
def test_without_an_approval_no_command_may_run_and_the_rest_goes_on(
    command: str, options: list[str], typed: str | None, shown: bool, saved: Machine, runs: Shelf, capsys: Capture
) -> None:
    assert saved.run(command, *options, typed=typed) == 0
    out = capsys.readouterr().out
    assert (SHOWN in out) is shown and out.count(NOT_RUN) == 1
    assert "--quiet" in options or out.endswith(f"==> Nothing to {command}\n")
    assert RUN in saved.screen.getvalue() or not shown
    assert not saved.home.approved.exists()


@pytest.mark.parametrize("options", [[], ["--quiet"], ["--no-confirm"], ["--no-confirm", "--quiet"]])
@pytest.mark.parametrize("command", ["save", "restore"])
def test_approve_commands_shows_them_and_lets_them_run_until_one_changes(
    command: str, options: list[str], saved: Machine, runs: Shelf, capsys: Capture
) -> None:
    assert saved.run(command, "--approve-commands", *options, typed="") == 0
    out = capsys.readouterr().out
    assert SHOWN in out and NOT_RUN not in out and saved.screen.getvalue() == ""
    assert "made-up-word" not in saved.home.approved.read_text(encoding="utf-8")
    for again in (["save", *options], ["restore", *options], ["save", "--approve-commands", *options]):
        assert saved.run(*again) == 0
        assert "commands" not in capsys.readouterr().out
    runs.runs = {"setting dock size": [("save", "drop it")]}
    assert saved.run(command, *options) == 0
    assert NOT_RUN in capsys.readouterr().out


def test_approving_commands_is_no_yes_to_the_list(saved: Machine, runs: Shelf, github: GitHub, capsys: Capture) -> None:
    saved.write(".zprofile", "changed\n")
    commits = github.commits()
    assert saved.run("save", "--approve-commands", typed="n\n") == 0
    assert "Save this to the settings repo?" in saved.screen.getvalue() and RUN not in saved.screen.getvalue()
    assert capsys.readouterr().out.endswith("==> Nothing was saved\n") and github.commits() == commits


@pytest.mark.parametrize("command", [["status"], ["compare", "laptop"]])
def test_status_and_compare_neither_show_commands_nor_ask_about_them(
    command: list[str], github: GitHub, saved: Machine, runs: Shelf, capsys: Capture
) -> None:
    github.edit("machines/laptop/kitroll.toml", "")
    assert saved.run(*command, typed="y\n") == 0
    assert "commands" not in capsys.readouterr().out and RUN not in saved.screen.getvalue()
    assert not saved.home.approved.exists()


def test_a_save_names_what_a_new_command_didnt_save(saved: Machine, runs: Shelf, capsys: Capture) -> None:
    runs.runs = {"setting vase": [("save", "false")]}
    runs.unsaved = {"setting vase": "its save command failed", "setting lamp": "to keep it, name it"}
    for said in ("==> Seen, not saved\n    !! setting vase: its save command failed\n", ""):
        assert saved.run("save", "--approve-commands") == 0
        assert capsys.readouterr().out.endswith(f"{said}==> Nothing to save\n")
    assert "setting lamp" not in saved.log()


SAVE, RESTORE = 'cp made-up.db "$KITROLL_FILE"', 'cp "$KITROLL_FILE" made-up.db'
EXPORT = f"export {VIEWER}"


def add_commands(mac: Machine, save: str = SAVE, restore: str = RESTORE) -> None:
    """Give the viewer these commands in kitroll.toml, in place of those it has."""
    path = mac.folder / "kitroll.toml"
    text = path.read_text(encoding="utf-8").partition("\n[app.")[0]
    path.write_text(
        f"{text}\n[app.{json.dumps(VIEWER)}]\nsave = '''{save}'''\nrestore = '''{restore}'''\n", encoding="utf-8"
    )


@pytest.fixture
def exported(saved: Machine, capsys: Capture) -> Machine:
    """A Mac that has saved what an app exports."""
    with_apps(saved, viewer={})
    saved.write("made-up.db", "made-up-value")
    add_commands(saved)
    assert saved.run("save", typed="y\ny\n") == 0
    return saved


def test_an_app_that_exports_its_settings_is_saved_and_restored_on_another_mac(
    github: GitHub, exported: Machine, capsys: Capture
) -> None:
    out = capsys.readouterr().out
    assert out == (
        "==> New or changed commands in kitroll.toml\n"
        f"    !! {EXPORT}: save: {SAVE}\n"
        f"    !! {EXPORT}: restore: {RESTORE}\n"
        "==> To save\n"
        "    kitroll.toml: changed\n"
        "    cask viewer: new\n"
        f"    {EXPORT}: new\n"
        "==> Saved desktop: 1 app, 1 app export, kitroll.toml\n"
    )
    assert github.files("desktop")[f"data/{VIEWER}/export"] == "made-up-value"
    commits = github.commits()
    assert exported.run("save") == 0 and github.commits() == commits
    assert capsys.readouterr().out == "==> Nothing to save\n"

    # Another Mac hasn't seen the commands, so nothing there runs one yet
    new = with_apps(take_over(github, "new"), viewer={})
    new.write("made-up.db", "other")
    waiting.write(new.home.waiting, {"file .zprofile": ""})
    assert new.run("status", "--json") == 0
    assert {"name": EXPORT, "why": app_commands.NOT_APPROVED} in json.loads(capsys.readouterr().out)["waiting"]
    assert "/bin/sh" not in new.log()
    for options, typed in ((["--no-confirm"], None), ([], "n\ny\n")):
        assert new.run("restore", *options, typed=typed) == 1
        assert f"    FAIL {EXPORT}: {app_commands.NOT_APPROVED}\n" in capsys.readouterr().out
    assert (new.user / "made-up.db").read_text() == "other" and "/bin/sh" not in new.log()
    assert new.run("restore", typed="y\ny\n") == 0
    out = capsys.readouterr().out
    assert f"==> To restore\n    {EXPORT}: changed\n" in out and f"    ok {EXPORT}\n" in out
    assert (new.user / "made-up.db").read_text() == "made-up-value"
    (backup,) = new.home.backup.glob(f"*/data/{VIEWER}/export")
    assert backup.read_text() == "other"
    assert new.run("restore") == 0 and new.run("status") == 0
    assert "==> Nothing to restore\n" in capsys.readouterr().out

    hidden = exported.log() + new.log() + github.git("log", "--format=%B", "main")
    assert f"{EXPORT}: new" in hidden and "made-up" not in hidden and "KITROLL_FILE" not in hidden


@pytest.mark.parametrize("typed", ["y\ny\n", "n\ny\n", None])
def test_restore_with_a_url_runs_only_commands_that_somebody_approved_at_the_terminal(
    typed: str | None, github: GitHub, exported: Machine, capsys: Capture
) -> None:
    new = with_apps(Machine(github, "new"), viewer={})
    new.write("made-up.db", "other")
    capsys.readouterr()
    yes = typed == "y\ny\n"
    argv = ("restore", URL, *([] if typed else ["--no-confirm"]))
    assert new.run(*argv, typed=typed) == (0 if yes else 1)
    out = capsys.readouterr().out
    assert new.screen.getvalue().startswith(RUN + RESTORE_IT if typed else "")
    assert (f"    !! not approved, so not run: {EXPORT}. {HOW}\n" in out) is not yes
    assert (new.user / "made-up.db").read_text() == ("made-up-value" if yes else "other")
    assert ("/bin/sh" in new.log()) is yes and (new.user / ".zprofile").exists()  # the rest goes on
    if not yes:
        assert new.run("restore", "--no-confirm", "--approve-commands") == 0
        assert (new.user / "made-up.db").read_text() == "made-up-value"


def test_restore_with_a_url_runs_commands_that_its_option_approves(
    github: GitHub, exported: Machine, capsys: Capture
) -> None:
    new = with_apps(Machine(github, "new"), viewer={})
    new.write("made-up.db", "other")
    capsys.readouterr()
    assert new.run("restore", URL, "--no-confirm", "--approve-commands") == 0
    assert f"    !! {EXPORT}: restore: " in capsys.readouterr().out  # shown all the same
    assert (new.user / "made-up.db").read_text() == "made-up-value"


def test_an_import_that_fails_waits_with_the_file_and_shows_what_the_app_said(
    exported: Machine, capsys: Capture
) -> None:
    exported.write("made-up.db", "other")
    add_commands(exported, restore="echo made-up-problem >&2; false")
    capsys.readouterr()
    assert exported.run("restore", "--no-confirm", "--approve-commands") == 1
    file = exported.folder / f"data/{VIEWER}/export"
    why = f"its restore command failed (exit 1). To import it by hand, the file is {file}"
    assert f"    FAIL {EXPORT}: {why}: made-up-problem\n" in capsys.readouterr().out
    assert waiting.read(exported.home.waiting) == {EXPORT: why} and "made-up" not in exported.log()
    assert exported.run("save", "--no-confirm") == 0
    assert f"==> Waiting for a restore\n    {EXPORT}: {why}\n" in capsys.readouterr().out
    assert file.read_text() == "made-up-value"


def test_an_import_that_did_nothing_waits_so_that_a_save_leaves_what_was_saved(
    github: GitHub, exported: Machine, capsys: Capture
) -> None:
    """As with an app that asks about it on the screen, where nobody answers."""
    exported.write("made-up.db", "other")
    add_commands(exported, restore="true")
    capsys.readouterr()
    assert exported.run("restore", "--no-confirm", "--approve-commands") == 1
    file = f"data/{VIEWER}/export"
    why = "its restore command reported no error, but the app still exports what it did before. To import it by hand"
    assert f"    FAIL {EXPORT}: {why}, the file is {exported.folder / file}\n" in capsys.readouterr().out
    assert exported.run("save", "--no-confirm") == 0
    assert f"==> Waiting for a restore\n    {EXPORT}: {why}" in capsys.readouterr().out
    assert github.files("desktop")[file] == "made-up-value"
    # Once the app has it, however it got there, nothing waits
    exported.write("made-up.db", "made-up-value")
    assert exported.run("save", "--no-confirm") == 0 and waiting.read(exported.home.waiting) == {}


def test_deleting_an_export_that_waits_lets_the_next_save_take_what_the_app_has(
    github: GitHub, exported: Machine
) -> None:
    """The way out that docs/app-settings.md has for an export that is never the same on two Macs."""
    exported.write("made-up.db", "other")
    waiting.write(exported.home.waiting, {EXPORT: "its import failed"})
    file = f"data/{VIEWER}/export"
    assert exported.run("save", "--no-confirm") == 0 and github.files("desktop")[file] == "made-up-value"
    github.edit(f"machines/desktop/{file}", None)
    assert exported.run("save", "--no-confirm") == 0 and github.files("desktop")[file] == "other"
    assert waiting.read(exported.home.waiting) == {}


def test_an_export_that_works_again_is_saved_with_what_the_app_has_by_then(exported: Machine, capsys: Capture) -> None:
    add_commands(exported, save="false")
    assert exported.run("save", typed="y\ny\n") == 0
    assert exported.folder.joinpath(f"data/{VIEWER}/export").read_text() == "made-up-value"
    add_commands(exported)
    exported.write("made-up.db", "newer")
    capsys.readouterr()
    assert exported.run("save", typed="y\ny\n") == 0
    assert f"    {EXPORT}: changed\n" in capsys.readouterr().out
    assert exported.folder.joinpath(f"data/{VIEWER}/export").read_text() == "newer"


def test_a_save_says_so_if_a_new_command_fails(exported: Machine, capsys: Capture) -> None:
    exported.keep(".zprofile")
    assert exported.run("save", "--no-confirm") == 0  # without the commands, what was exported is gone
    add_commands(exported, save="false")
    capsys.readouterr()
    assert exported.run("save", "--no-confirm", "--approve-commands") == 0
    assert f"==> Seen, not saved\n    !! {EXPORT}: its save command failed (exit 1)\n" in capsys.readouterr().out


def test_what_another_mac_exported_needs_the_commands_in_kitroll_toml_first(
    github: GitHub, exported: Machine, capsys: Capture
) -> None:
    laptop = Machine(github, "laptop")
    assert laptop.run("add", URL, "--name", "laptop", "--no-confirm") == 0
    laptop.write("made-up.db", "other")
    capsys.readouterr()
    first = f'{EXPORT}: add save and restore under [app."{VIEWER}"]\n'
    assert laptop.run("compare", "desktop") == 0
    out = capsys.readouterr().out
    assert first in out.partition(f"==> To take these, first edit {laptop.folder / 'kitroll.toml'}\n")[2]
    assert laptop.run("compare", "desktop", "--take", EXPORT) == 1
    assert "add save and restore under" in capsys.readouterr().err

    # With them, it can be taken. Nobody has approved them on this Mac, so it waits for a restore that does
    add_commands(laptop)
    with_apps(laptop, viewer={})
    assert laptop.run("compare", "desktop", "--take", EXPORT) == 1
    out = capsys.readouterr().out
    assert f"    FAIL {EXPORT}: {app_commands.NOT_APPROVED}\n" in out and SAVE not in out
    assert github.files("laptop")[f"data/{VIEWER}/export"] == "made-up-value"
    assert (laptop.user / "made-up.db").read_text() == "other" and "/bin/sh" not in laptop.log()
    assert laptop.run("restore", "--no-confirm", "--approve-commands") == 0
    assert (laptop.user / "made-up.db").read_text() == "made-up-value"
    laptop.write("made-up.db", "other")
    capsys.readouterr()
    assert laptop.run("compare", "desktop", "--take", EXPORT) == 0  # an approved pair runs here too
    assert f"==> Changing this Mac\n    ok {EXPORT}\n" in capsys.readouterr().out


def test_what_was_saved_of_an_app_before_it_got_commands_is_left_alone_and_goes_with_the_next_save(
    github: GitHub, saved: Machine, capsys: Capture
) -> None:
    with_apps(saved, viewer={"theme": "dark", "zoom": 2})
    saved.write("made-up.db", "made-up-value")
    assert saved.run("save", "--no-confirm") == 0
    laptop = Machine(github, "laptop")
    assert laptop.run("add", URL, "--name", "laptop", "--no-confirm") == 0
    with_apps(laptop, viewer={"theme": "light"})
    for mac in (saved, laptop):
        add_commands(mac)
        mac.write("made-up.db", "made-up-value")
        mac.defaults.set(VIEWER, {"theme": "light"})
    capsys.readouterr()
    # A restore sets nothing of it, and neither does a compare with a Mac that saved it
    assert saved.run("restore", "--approve-commands") == 0
    assert "==> Nothing to restore\n" in capsys.readouterr().out
    assert laptop.run("compare", "desktop", typed="\n") == 0
    assert "setting com.example" not in capsys.readouterr().out
    assert laptop.run("compare", "desktop", "--take", f"setting {VIEWER}") == 1
    assert "or the app has commands there" in capsys.readouterr().err
    assert saved.defaults.here(VIEWER) == laptop.defaults.here(VIEWER) == {"theme": "light"}
    assert saved.run("save", "--no-confirm") == 0
    assert f"    setting {VIEWER}: 2 app settings: under skip\n    {EXPORT}: new\n" in capsys.readouterr().out
    assert "settings.toml" not in github.files("desktop")
    assert saved.run("save") == 0 and saved.run("restore") == 0
    assert capsys.readouterr().out == "==> Nothing to save\n==> Nothing to restore\n"


# What waits for a restore, and how one ends

GO_ON = "Go on? [Return or n is the next step, q stops] "
PRIVACY = "System Settings > Privacy & Security"


@pytest.fixture
def wiped(github: GitHub, exported: Machine, capsys: Capture) -> Machine:
    """A Mac that isn't set up again yet after it was wiped. What it had can't all come back with one restore: the App
    Store doesn't give its app, the editor runs, and what the viewer exported can't be imported."""
    exported.brew.here = ['cask "editor"', 'cask "viewer"', 'mas "broken-notes", id: 1']
    with_apps(exported, viewer={}, editor={"theme": "dark", "width": 4})
    exported.brew.here = [*exported.brew.here, 'mas "broken-notes", id: 1']
    install(exported.applications, "Player", "com.example.player")
    add_commands(exported, restore="echo made-up-problem >&2; false")
    path = exported.folder / "kitroll.toml"
    path.write_text(f'steps = ["{OWN}"]\n{path.read_text()}[app."com.example.player"]\ndownload = "{PAGE}"\n')
    exported.system.set(system.POWER, "AC Power:\n sleep 1\n")
    assert exported.run("save", "--no-confirm", "--approve-commands") == 0
    new = with_apps(Machine(github, "new"), viewer={}, editor={"width": 5})
    new.name, new.folder = "desktop", new.home.repo / "machines/desktop"
    at_defaults(new)
    new.write("made-up.db", "other")
    new.desktop.running.append(new.applications / "Editor.app")
    capsys.readouterr()
    return new


def restore(mac: Machine, *options: str, typed: str, all_on_screen: bool = True) -> int:
    """Run restore with a yes to its commands, to its restore and to the App Store, and then type this."""
    return mac.run("restore", URL, *options, typed=f"y\ny\ny\n{typed}", all_on_screen=all_on_screen)


def test_restore_with_a_url_ends_with_the_checklist_and_what_waits_is_on_it(wiped: Machine) -> None:
    assert restore(wiped, typed="\n" * 7) == 1  # as the restore, in which something failed
    before, _, steps = wiped.screen.getvalue().partition("kitroll: the log is")[0].partition("==> Step 1 ")
    file = wiped.folder / f"data/{VIEWER}/export"
    assert f"==> Step 1 {steps}" == (
        "==> Step 1 of 7: sign in to the App Store\n    to get broken-notes\n"
        f"Open the App Store?{ASK}"
        f"==> Step 2 of 7: download Player\n    from {PAGE}\n"
        f"Open this page?{ASK}"
        "==> Step 3 of 7: close Editor\n    with Quit in its menu, so that a restore can set its settings\n"
        f"{GO_ON}"
        "==> Step 4 of 7: import the settings of Viewer\n"
        f"    in the app itself, since kitroll couldn't. The file is {file}\n"
        f"Open Viewer?{ASK}"
        # Not for the export, which would only fail again
        "==> Step 5 of 7: run kitroll restore\n    to get what waits for it: 1 app, 2 app settings\n"
        f"{GO_ON}"
        "==> Step 6 of 7: set Remote Login\n    in System Settings > General > Sharing: on\n"
        "    then close it with Done: until then, no other pane opens\n"
        f"Open System Settings?{ASK}"
        f"==> Step 7 of 7: {OWN}\n{GO_ON}"
    )
    login = f"{PANES}Sharing-Settings.extension?Services_RemoteLogin"
    assert wiped.desktop.opened == ["macappstore://showUpdatesPage", PAGE, VIEWER, login]
    # What failed is listed with why. What is left is only in the checklist
    assert "    FAIL mas broken-notes: " in before and "Player" not in before and "left to you" not in before
    log = wiped.log()
    assert OWN not in log and "Sharing: ***\n" in log and "made-up-problem" not in log


def test_what_waits_leaves_the_checklist_once_this_mac_has_it(wiped: Machine, capsys: Capture) -> None:
    def todos() -> list[str]:
        assert wiped.run("checklist") == 0
        lines = [line.partition(": ")[2] for line in capsys.readouterr().out.splitlines() if line.startswith("==> ")]
        return lines[:-1]  # without the user's own

    assert restore(wiped, typed="q\n") == 1
    first, last = ["sign in to the App Store", "download Player"], ["run kitroll restore", "set Remote Login"]
    by_hand = ["import the settings of Viewer"]
    assert todos() == [*first, "close Editor", *by_hand, *last]
    wiped.desktop.running.clear()
    install(wiped.applications, "Player", "com.example.player")
    assert todos() == [first[0], *by_hand, *last]
    # The restore does its part, and what fails again has its step again
    assert wiped.run("restore", "--no-confirm") == 1
    assert capsys.readouterr().out.endswith(left_to_you(4)) and wiped.defaults.here(EDITOR)["theme"] == "dark"
    assert todos() == [first[0], *by_hand, *last]
    wiped.brew.here = [*wiped.brew.here, 'mas "broken-notes", id: 1']
    assert todos() == [*by_hand, last[1]]
    wiped.write("made-up.db", "made-up-value")  # imported in the app
    assert todos() == [last[1]]
    wiped.system.set(system.SERVICES, system.services('"com.openssh.sshd" => enabled'))
    # The user's own step is no reason for a line
    assert todos() == [] and wiped.run("restore", "--no-confirm") == 0
    assert capsys.readouterr().out == "==> Nothing to restore\n"


NOTES = 'mas "Notes", id: 1'
SIGNED_IN = "Is somebody signed in to the App Store on this Mac? If not, its apps wait, and the rest goes on. [y/N] "
NOT_APPLIED = "    !! still waiting: mas Notes. For that, somebody has to sign in to the App Store first. "


@pytest.fixture
def with_store_app(saved: Machine, new: Machine, capsys: Capture) -> Machine:
    """A new Mac that is set up, and that nothing was restored to yet. It should get two apps, one of them from the App
    Store."""
    saved.brew.here = ['cask "viewer"', NOTES]
    assert saved.run("save", "--no-confirm") == 0
    assert new.run("restore", URL, typed="n\n") == 0
    capsys.readouterr()
    return new


def test_without_a_sign_in_the_apps_from_the_app_store_wait_and_the_rest_goes_on(
    with_store_app: Machine, github: GitHub, capsys: Capture
) -> None:
    """mas would wait for the sign-in, and everything after it too."""
    mac = with_store_app
    assert mac.run("restore", typed="y\nn\n") == 0
    out = capsys.readouterr().out
    assert SIGNED_IN in mac.screen.getvalue() and NOT_APPLIED in out and "FAIL" not in out
    assert "    ok cask viewer\n" in out and "    ok file .zprofile\n" in out
    assert mac.brew.asked == ['cask "viewer"']
    # It isn't taken for removed, and the checklist has the sign-in
    assert mac.run("save", "--no-confirm") == 0 and NOTES in github.files("desktop")["Brewfile"]
    assert mac.run("checklist") == 0
    assert "sign in to the App Store\n    to get Notes\n" in capsys.readouterr().out
    # Once somebody is
    assert mac.run("restore", typed="y\ny\n") == 0
    assert mac.brew.asked == ['cask "viewer"', NOTES] and waiting.read(mac.home.waiting) == {}


@pytest.mark.parametrize("typed", [None, "y\ny\n"], ids=["in a script", "at a terminal"])
def test_no_confirm_doesnt_say_that_somebody_is_signed_in(
    typed: str | None, with_store_app: Machine, capsys: Capture
) -> None:
    mac = with_store_app
    assert mac.run("restore", "--no-confirm", typed=typed) == 0
    assert NOT_APPLIED in capsys.readouterr().out and SIGNED_IN not in mac.screen.getvalue()
    assert mac.brew.asked == ['cask "viewer"']


def test_nothing_is_restored_without_an_answer_about_the_app_store(with_store_app: Machine) -> None:
    """After Ctrl+D."""
    assert with_store_app.run("restore", typed="y\n") == 1
    assert "needs an answer" in with_store_app.screen.getvalue() and with_store_app.brew.asked == []


@pytest.mark.parametrize(("typed", "asked"), [("y\n", [NOTES]), ("n\n", []), (None, [])])
def test_what_is_taken_from_another_mac_asks_about_the_app_store_too(
    typed: str | None, asked: list[str], saved: Machine, laptop: Machine
) -> None:
    saved.brew.here = [NOTES]
    assert saved.run("save", "--no-confirm") == 0
    assert laptop.run("compare", "desktop", "--take", "mas Notes", typed=typed) == 0
    assert laptop.brew.asked == asked and ("mas Notes" in (waiting.read(laptop.home.waiting) or {})) != bool(asked)


def test_another_kitroll_can_run_while_the_checklist_of_a_restore_is_open(
    wiped: Machine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A step can be to run kitroll restore."""

    def is_running() -> None:
        raise AssertionError("another kitroll would wait")

    def open_(*_: object, **__: object) -> Completed:
        with hold(wiped.home.lock, is_running):
            return Completed(0, b"", "")

    monkeypatch.setattr(wiped.desktop, "open", open_)
    assert restore(wiped, typed="\nq\n") == 1
    assert "==> Step 2 of 7" in wiped.screen.getvalue() and "didn't open" not in wiped.screen.getvalue()


@pytest.mark.parametrize("typed", ["", "q\n"])
def test_the_checklist_comes_too_if_there_was_nothing_to_restore_and_ends_without_an_error(
    typed: str, github: GitHub, saved: Machine, new: Machine
) -> None:
    at_defaults(new)
    new.write(".zprofile", "export A=1\n")
    assert new.run("restore", URL, typed=typed, all_on_screen=True) == 0
    shown = new.screen.getvalue()
    assert "==> Nothing to restore\n==> Step 1 of 2: run sudo pmset -c sleep\n" in shown
    assert "Step 2" not in shown and RESTORE_IT not in shown


def test_restore_with_a_url_says_so_if_nothing_is_left(new: Machine) -> None:
    assert new.run("restore", URL, typed="y\n", all_on_screen=True) == 0
    assert new.screen.getvalue().endswith("    ok file .zprofile\n==> Nothing is left to you\n")


@pytest.mark.parametrize(("typed", "code"), [("y\nn\n", 0), ("y\n", 1)])
def test_there_is_no_checklist_after_a_no_to_the_restore(typed: str, code: int, wiped: Machine) -> None:
    """Or after Ctrl+D."""
    assert wiped.run("restore", URL, typed=typed, all_on_screen=True) == code
    assert "==> Step" not in wiped.screen.getvalue() and "left to you" not in wiped.screen.getvalue()
    # Before the first restore, everything waits for it, and nothing has failed yet
    assert wiped.run("checklist", typed="n\n" * 7, all_on_screen=True) == 0
    shown = wiped.screen.getvalue()
    assert "Step 3 of 6: close Editor\n" in shown and "import" not in shown and wiped.desktop.opened == []
    assert (
        "Step 4 of 6: run kitroll restore\n    to get what waits for it: 1 config file, 1 app, 2 app settings, "
        in shown
    )


@pytest.mark.parametrize(
    ("options", "typed", "all_on_screen"),
    [
        (["--no-confirm"], None, False),
        (["--no-confirm"], "", True),
        ([], "y\ny\ny\n", False),  # the output goes to a file, so nobody sees a step to answer the question about it
    ],
)
def test_restore_with_a_url_ends_with_a_line_if_nobody_can_go_through_the_checklist(
    options: list[str], typed: str | None, all_on_screen: bool, wiped: Machine, capsys: Capture
) -> None:
    assert wiped.run("restore", URL, *options, typed=typed, all_on_screen=all_on_screen) == 1
    out = wiped.screen.getvalue() if all_on_screen else capsys.readouterr().out
    # Commands that nobody approved only need another restore, so there is no step to import by hand
    out = out.partition("kitroll: the log is")[0]
    assert out.endswith(left_to_you(6 if options else 7)) and "==> Step" not in out
    assert wiped.desktop.opened == []


@pytest.mark.parametrize("options", [["--no-confirm"], []])
def test_the_line_after_a_restore_counts_the_users_own_steps_and_a_later_one_doesnt(
    options: list[str], saved: Machine, new: Machine, capsys: Capture
) -> None:
    """None of them is done on a Mac that was just restored. Later, kitroll can't tell."""
    path = saved.folder / "kitroll.toml"
    path.write_text(f'steps = ["{OWN}"]\n{path.read_text()}')
    assert saved.run("save", "--no-confirm") == 0
    capsys.readouterr()
    assert new.run("restore", URL, *options, typed=None if options else "y\n") == 0
    assert capsys.readouterr().out.endswith(f"    ok file .zprofile\n{left_to_you(1)}")
    assert new.run("restore", "--no-confirm") == 0
    assert capsys.readouterr().out == "==> Nothing to restore\n"


def test_after_a_no_a_restore_says_nothing_about_the_checklist(wiped: Machine, capsys: Capture) -> None:
    assert wiped.run("restore", URL, typed="n\nn\n") == 0
    capsys.readouterr()
    assert wiped.run("restore", typed="n\nn\n") == 0
    assert capsys.readouterr().out.endswith("==> Nothing was restored\n")


def test_what_a_restore_needs_full_disk_access_for_is_a_step_and_no_note(guarded: Machine) -> None:
    assert guarded.run("restore", "--no-confirm") == 1
    assert guarded.run("checklist", typed="\nn\n", all_on_screen=True) == 0
    assert guarded.screen.getvalue() == (
        f"==> Step 1 of 2: allow Full Disk Access in {PRIVACY}\n"
        f"    for the app that kitroll runs in, such as Terminal, to get setting {TEXTEDIT}, setting {VIEWER}\n"
        "    only if everything that runs in that app may read your mail, messages and the like\n"
        "    then quit that app and open it again\n"
        f"Open System Settings?{ASK}"
        "==> Step 2 of 2: run kitroll restore\n    to get what waits for it: 1 setting, 1 app setting\n"
        f"{GO_ON}"
    )
    assert guarded.desktop.opened == [f"{PANES}settings.PrivacySecurity.extension?Privacy_AllFiles"]


# Permissions


@pytest.fixture
def allowed(saved: Machine, capsys: Capture) -> Machine:
    """A Mac that has saved what two of its apps were allowed, with one more that was refused."""
    with_apps(saved, viewer={"theme": "dark"}, editor={"theme": "dark"})
    allow(saved, "accessibility", VIEWER)
    allow(saved, "accessibility", EDITOR)
    allow(saved, "full_disk_access", VIEWER)
    allow(saved, "screen_recording", EDITOR, REFUSED)
    assert saved.run("save", "--no-confirm") == 0
    capsys.readouterr()
    return saved


def allow(mac: Machine, table: str, app: str, *value: int) -> None:
    mac.privacy.allow(ALLOWED_IN[table].known_as, app, *value)


def test_what_apps_were_allowed_is_one_step_for_each_pane_on_another_mac(
    github: GitHub, allowed: Machine, capsys: Capture
) -> None:
    saved = github.files("desktop")["checklist.toml"]
    assert saved.startswith(
        f'[accessibility]\n"{EDITOR}" = "Editor"\n"{VIEWER}" = "Viewer"\n\n[full_disk_access]\n"{VIEWER}" = "Viewer"\n'
    )
    assert "screen_recording" not in saved
    new = with_apps(take_over(github, "new"), viewer={"theme": "dark"}, editor={"theme": "dark"})
    record = new.privacy.record.read_bytes()
    assert new.run("restore", "--no-confirm") == 0
    assert capsys.readouterr().out.endswith(left_to_you(2))
    assert new.run("checklist", typed="\n\n", all_on_screen=True) == 0
    assert new.screen.getvalue() == (
        "==> Step 1 of 2: allow Accessibility (or Device Control and Data Access) in "
        f"{PRIVACY}\n    for Editor\n    for Viewer\nOpen System Settings?{ASK}"
        f"==> Step 2 of 2: allow Full Disk Access in {PRIVACY}\n    for Viewer\nOpen System Settings?{ASK}"
    )
    opens = [f"{PANES}settings.PrivacySecurity.extension?Privacy_{name}" for name in ("Accessibility", "AllFiles")]
    assert new.desktop.opened == opens
    assert new.privacy.record.read_bytes() == record  # it is up to the person

    for table, app in (("accessibility", EDITOR), ("accessibility", VIEWER), ("full_disk_access", VIEWER)):
        allow(new, table, app)
    assert new.run("checklist") == 0 and new.run("save") == 0
    assert capsys.readouterr().out == "==> Nothing is left to you\n==> Nothing to save\n"


def test_what_an_app_was_allowed_can_be_taken_from_another_mac(
    github: GitHub, allowed: Machine, laptop: Machine, capsys: Capture
) -> None:
    with_apps(laptop, viewer={"theme": "dark"})
    name = f"permission accessibility {VIEWER}"
    assert laptop.run("compare", "desktop", "--take", name) == 0
    assert capsys.readouterr().out.endswith(f"==> Saved laptop: taken from desktop, 1 permission\n{left_to_you(1)}")
    assert github.files("laptop")["checklist.toml"].startswith(f'[accessibility]\n"{VIEWER}" = "Viewer"\n')
    assert EDITOR not in github.files("laptop")["checklist.toml"]
    assert waiting.read(laptop.home.waiting) == {name: f"{ALLOWED_IN['accessibility'].todo} for Viewer"}


def test_without_full_disk_access_what_apps_were_allowed_stays_and_is_said_once(
    github: GitHub, allowed: Machine, capsys: Capture
) -> None:
    before = github.files("desktop")
    allowed.privacy.protect()
    assert allowed.run("save", "--no-confirm") == 0
    names = (f"accessibility {EDITOR}", f"accessibility {VIEWER}", f"full_disk_access {VIEWER}")
    why = "kitroll needs Full Disk Access to read which ones were allowed"
    lines = "".join(f"    permission {name}: {why}\n" for name in names)
    assert capsys.readouterr().out == (
        f"==> Waiting for a restore\n{lines}{needs_access('permission')}==> Nothing to save\n"
    )
    assert github.files("desktop") == before
    assert allowed.run("status", "--json") == 0
    seen = json.loads(capsys.readouterr().out)
    assert "permission" in [item["name"] for item in seen["not_saved"]] and seen["to_save"] == []
    allowed.keep(".zprofile", skip=["permission"])
    assert allowed.run("status") == 0
    out = capsys.readouterr().out
    assert "Full Disk Access" not in out and f"permission accessibility {VIEWER}: under skip" in out


def test_full_disk_access_for_kitroll_and_for_an_app_is_one_step(allowed: Machine) -> None:
    """Without it, kitroll can't see that the viewer has it already."""
    allowed.defaults.protect(VIEWER)
    allowed.privacy.protect()
    waiting.write(allowed.home.waiting, {f"setting {VIEWER} theme": "made-up"})
    assert allowed.run("checklist", typed="n\n\nq\n", all_on_screen=True) == 0
    shown = allowed.screen.getvalue()
    assert (
        f"allow Full Disk Access in {PRIVACY}\n"
        f"    for the app that kitroll runs in, such as Terminal, to get setting {VIEWER}\n"
        "    only if everything that runs in that app may read your mail, messages and the like\n"
        "    then quit that app and open it again\n"
        "    for Viewer\n"
        f"Open System Settings?{ASK}"
    ) in shown
    assert shown.count("allow Full Disk Access") == 1 and "skipped without" not in shown
