"""What a restore keeps of what it replaces, and what is on the waiting list after a save."""

import json
import re
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

import apples
import pytest
from brew import INSTALL, Brew
from bundles import install
from defaults import from_xml
from macs import URL, GitHub, Machine

from kitroll import waiting
from kitroll.asking import Asker
from kitroll.runner import Completed

DOCK, TERMINAL, VIEWER = "com.apple.dock", "com.apple.Terminal", "com.example.viewer"
Capture = pytest.CaptureFixture[str]
# A domain, what the folder has of it, what this Mac has now, the item that differs, and what a restore replaces of it
Case = tuple[str, Mapping[str, object], Mapping[str, object], str, str]


@pytest.fixture
def github(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> GitHub:
    return GitHub(tmp_path, monkeypatch)


@pytest.fixture
def mac(github: GitHub) -> Machine:
    """A Mac with an app, not set up yet."""
    mac = Machine(github, "desktop")
    install(mac.applications, "Viewer", VIEWER)
    mac.brew.knows(viewer=("Viewer", VIEWER))
    mac.brew.here = ['cask "viewer"']
    return mac


@pytest.fixture
def saved(mac: Machine, capsys: Capture) -> Machine:
    """The same Mac, set up, with a config file in its folder."""
    add(mac)
    mac.write(".zprofile", "export A=1\n")
    mac.keep(".zprofile")
    assert mac.run("save", "--no-confirm") == 0
    capsys.readouterr()
    return mac


def add(mac: Machine) -> None:
    assert mac.run("add", URL, "--name", "desktop", "--no-confirm") == 0


def replacement(github: GitHub) -> Machine:
    """Another Mac that is the desktop from now on, after a no to the restore. So it has no waiting list yet."""
    new = Machine(github, "new")
    assert new.run("restore", URL, "--name", "desktop", typed="n\n") == 0
    new.folder = new.home.repo / "machines/desktop"
    return new


def in_backups(mac: Machine) -> dict[str, str]:
    """The text of each file in the backups, by its path in the backup that it is in."""
    files = [path for path in mac.home.backup.glob("*/**/*") if path.is_file()]
    return {str(Path(*path.relative_to(mac.home.backup).parts[1:])): _text(path) for path in files}


def _text(path: Path) -> str:
    if path.suffix != ".plist":
        return path.read_text(encoding="utf-8")
    return json.dumps(from_xml(path.read_bytes()), sort_keys=True, default=str)


# What kitroll doesn't save of this Mac, and a restore replaces


def web_link(mac: Machine) -> Case:
    """Since the save, somebody put a folder and a web page in the Dock. kitroll doesn't know the page."""
    for name in ("Downloads", "Code", "Work"):
        (mac.user / name).mkdir()
    downloads, code, work = (
        apples.folder(mac.user / name, number) for number, name in enumerate(("Downloads", "Code", "Work"), 3000)
    )
    page = {"GUID": 9, "tile-type": "url-tile", "tile-data": {"label": "Wiki", "url": {"_CFURLString": "https://x"}}}
    here = {"persistent-others": [downloads, code, work, page]}
    return DOCK, {"persistent-others": [downloads, code]}, here, "persistent-others", "Work"


def private_now(_: Machine) -> Case:
    """The value that the app has now is one that the rules leave out."""
    return VIEWER, {"sender": "none"}, {"sender": "mia@example.com"}, "sender", "mia@example.com"


def other_profile(_: Machine) -> Case:
    """One of Apple's profiles was changed here, and isn't the default one here."""
    default = "Default Window Settings"
    there, here = apples.new_profiles(), apples.new_profiles()
    there["Pro"]["columnCount"], here["Pro"]["WindowTitle"] = 100, "my own title"
    return (
        TERMINAL,
        {"Window Settings": there, default: "Pro"},
        {"Window Settings": here, default: "Clear Dark"},
        "Window Settings Pro",
        "my own title",
    )


@pytest.mark.parametrize("case", [web_link, private_now, other_profile])
def test_what_kitroll_doesnt_save_is_in_the_backup_and_nowhere_else(
    case: Callable[[Machine], Case], github: GitHub, mac: Machine, capsys: Capture
) -> None:
    domain, there, here, name, lost = case(mac)
    mac.defaults.set(domain, there)
    add(mac)
    mac.defaults.set(domain, here)
    capsys.readouterr()
    assert mac.run("restore", "--no-confirm") == 0
    out = capsys.readouterr().out
    assert lost not in str(mac.defaults.here(domain)), "the restore replaced it"
    assert lost in "".join(in_backups(mac).values())
    assert f"    setting {domain} {name}: changed" in out and f"{name}: new" not in out
    (backup,) = mac.home.backup.iterdir()
    assert backup.stat().st_mode & 0o777 == 0o700
    # A save after it doesn't take it either
    assert mac.run("save", "--no-confirm") == 0
    assert lost not in out + capsys.readouterr().out + mac.log() + str(github.files())
    assert lost not in github.git("log", "--format=%B", "main")


def test_a_setting_that_isnt_here_is_new_and_makes_no_backup(mac: Machine, capsys: Capture) -> None:
    mac.defaults.set(DOCK, {"autohide": True})
    mac.defaults.set(VIEWER, {"theme": "dark"})
    add(mac)
    mac.defaults.set(DOCK, {})
    mac.defaults.set(VIEWER, {})
    capsys.readouterr()
    assert mac.run("restore", "--no-confirm") == 0
    out = capsys.readouterr().out
    assert f"    setting {DOCK} autohide: new: on\n    setting {VIEWER} theme: new: dark\n" in out
    assert "What this replace" not in out and not mac.home.backup.exists()


GERMAN, FRENCH = (
    {"InputSourceKind": "Keyboard Layout", "KeyboardLayout Name": name, "KeyboardLayout ID": number}
    for name, number in (("German", 3), ("French", 1))
)
SOURCES = "AppleEnabledInputSources"


@pytest.mark.parametrize(
    ("domain", "there", "here", "kept"),
    [
        # Only the one that is replaced, out of a list
        (
            "com.apple.HIToolbox",
            {SOURCES: [GERMAN]},
            {SOURCES: [FRENCH, {"odd": 1}, GERMAN | {"KeyboardLayout ID": 9}]},
            {"data/com.apple.HIToolbox/AppleEnabledInputSources.plist": {"German": GERMAN | {"KeyboardLayout ID": 9}}},
        ),
        ("com.apple.HIToolbox", {SOURCES: [GERMAN]}, {SOURCES: [FRENCH, {"odd": 1}]}, None),
        # What isn't as kitroll knows it is replaced as a whole
        (
            "com.apple.finder",
            {"DesktopViewSettings": {"GroupBy": "Kind"}},
            {"DesktopViewSettings": ["odd"]},
            {"settings.toml": '["com.apple.finder"]\n"DesktopViewSettings/GroupBy" = ["odd"]'},
        ),
        # What macOS has as it started, or what somebody set back, is what this Mac had too
        (DOCK, {"autohide": True}, {"autohide": False}, {"settings.toml": f'["{DOCK}"]\nautohide = false'}),
    ],
)
def test_a_backup_has_what_was_in_the_place_of_each_setting(
    domain: str,
    there: Mapping[str, object],
    here: Mapping[str, object],
    kept: Mapping[str, object] | None,
    mac: Machine,
    capsys: Capture,
) -> None:
    mac.defaults.set(domain, there)
    add(mac)
    mac.defaults.set(domain, here)
    capsys.readouterr()
    assert mac.run("restore", "--no-confirm") == 0
    lines = capsys.readouterr().out.splitlines()
    assert ("changed" if kept else "new") in next(line for line in lines if line.startswith(f"    setting {domain}"))
    assert {name: text.partition("  #")[0] for name, text in in_backups(mac).items()} == {
        name: value if isinstance(value, str) else json.dumps(value, sort_keys=True)
        for name, value in (kept or {}).items()
    }


def test_a_part_that_cant_back_up_replaces_nothing_and_the_next_one_goes_on(saved: Machine, capsys: Capture) -> None:
    saved.defaults.set(DOCK, {"autohide": True})
    assert saved.run("save", "--no-confirm") == 0
    saved.write(".zprofile", "mine\n")
    saved.defaults.set(DOCK, {})
    saved.home.backup.touch()  # so no folder can be made there
    capsys.readouterr()
    assert saved.run("restore", "--no-confirm") == 1
    out = capsys.readouterr().out
    assert "    FAIL file .zprofile: " in out and f"    ok setting {DOCK} autohide\n" in out
    assert (saved.user / ".zprofile").read_text() == "mine\n"
    assert "file .zprofile" in (waiting.read(saved.home.waiting) or {})


# What changes after the look at this Mac


def test_a_file_that_is_edited_while_the_question_is_open_is_in_the_backup(
    github: GitHub, saved: Machine, monkeypatch: pytest.MonkeyPatch
) -> None:
    github.edit("machines/desktop/files/.zprofile", "from GitHub\n")

    def edit_first(*_: object) -> bool:
        saved.write(".zprofile", "an hour of work\n")
        return True

    monkeypatch.setattr(Asker, "yes", edit_first)
    assert saved.run("restore") == 0
    assert (saved.user / ".zprofile").read_text() == "from GitHub\n"
    assert in_backups(saved) == {"files/.zprofile": "an hour of work\n"}


@pytest.mark.parametrize("closed", ["at the question", "while Homebrew installs"])
def test_what_an_app_stores_as_it_quits_is_in_the_backup(
    closed: str, github: GitHub, saved: Machine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """kitroll asks for it to be closed first, and some apps store a change only then."""
    saved.brew.here = ['brew "gh"', 'cask "viewer"']
    saved.defaults.set(VIEWER, {"zoom": 1.5})
    assert saved.run("save", "--no-confirm") == 0
    saved.brew.here = ['cask "viewer"']
    saved.defaults.set(VIEWER, {"zoom": 2.5})
    saved.desktop.running.append(saved.applications / "Viewer.app")
    run = Brew.run

    def close() -> None:
        saved.defaults.set(VIEWER, {"zoom": 3.5})
        saved.desktop.running.clear()

    def yes(*_: object) -> bool:
        if closed == "at the question":
            close()
        return True

    def install_slowly(brew: Brew, args: Sequence[str], **options: Any) -> Completed:
        if args[1:] == INSTALL and closed == "while Homebrew installs":
            close()
        return run(brew, args, **options)

    monkeypatch.setattr(Asker, "yes", yes)
    monkeypatch.setattr(Brew, "run", install_slowly)
    assert saved.run("restore") == 0
    assert saved.defaults.here(VIEWER) == {"zoom": 1.5}
    assert "3.5" in "".join(in_backups(saved).values()) and "2.5" not in "".join(in_backups(saved).values())


@pytest.mark.parametrize("fails", [False, True])
def test_an_app_exports_its_settings_again_before_an_import(
    fails: bool, saved: Machine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """If it can't by then, what it exported before the question is kept."""
    stored = saved.write("made-up.db", "saved")
    commands = """save = 'cp made-up.db "$KITROLL_FILE"'\nrestore = 'cp "$KITROLL_FILE" made-up.db'\n"""
    with (saved.folder / "kitroll.toml").open("a", encoding="utf-8") as file:
        file.write(f'[app."{VIEWER}"]\n{commands}')
    assert saved.run("save", "--no-confirm", "--approve-commands") == 0
    stored.write_text("before the question")

    def change_first(*_: object) -> bool:
        stored.unlink() if fails else stored.write_text("while it was open")
        return True

    monkeypatch.setattr(Asker, "yes", change_first)
    assert saved.run("restore") == 0
    assert stored.read_text() == "saved"
    now = "before the question" if fails else "while it was open"
    assert in_backups(saved) == {f"data/{VIEWER}/export": now}


def test_an_app_whose_settings_cant_be_read_for_the_backup_is_left_alone(
    saved: Machine, monkeypatch: pytest.MonkeyPatch, capsys: Capture
) -> None:
    saved.defaults.set(VIEWER, {"theme": "dark"})
    assert saved.run("save", "--no-confirm") == 0
    saved.defaults.set(VIEWER, {"theme": "light"})

    def protect_first(*_: object) -> bool:
        saved.defaults.protect(VIEWER)
        return True

    monkeypatch.setattr(Asker, "yes", protect_first)
    capsys.readouterr()
    assert saved.run("restore") == 1
    assert f"    FAIL setting {VIEWER} theme: kitroll needs Full Disk Access" in capsys.readouterr().out
    assert saved.defaults.here(VIEWER) == {"theme": "light"} and not saved.home.backup.exists()


# After a save that couldn't push


def test_what_a_save_couldnt_push_doesnt_wait(github: GitHub, saved: Machine) -> None:
    new = replacement(github)
    new.write(".vimrc", "set number\n")
    new.keep(".zprofile", ".vimrc")
    github.why_not_private = ["no answer"]
    assert new.run("save", "--no-confirm") == 1  # committed, and not pushed
    new.write(".vimrc", "set nonumber\n")
    assert new.run("save", "--no-confirm") == 0
    assert github.files("desktop")["files/.vimrc"] == "set nonumber\n"
    assert "file .zprofile" in (waiting.read(new.home.waiting) or {}), "this Mac never got that one"


def test_what_this_mac_has_by_now_doesnt_wait_also_if_the_push_fails_again(github: GitHub, saved: Machine) -> None:
    new = replacement(github)
    new.write(".vimrc", "set number\n")
    new.keep(".zprofile", ".vimrc")
    github.why_not_private = ["no answer", "no answer"]
    assert new.run("save", "--no-confirm") == 1
    new.write(".zprofile", "export A=1\n")  # as the folder has it, so there is nothing to save
    assert new.run("save", "--no-confirm") == 1
    new.write(".zprofile", "export A=2\n")
    assert new.run("save", "--no-confirm") == 0
    assert github.files("desktop")["files/.zprofile"] == "export A=2\n"


# When it was last saved


def test_scripts_get_the_time_of_the_last_save_in_utc(saved: Machine, capsys: Capture) -> None:
    assert saved.run("status", "--json") == 0
    last_saved = json.loads(capsys.readouterr().out)["last_saved"]
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", last_saved)
