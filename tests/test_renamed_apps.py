"""Apps that aren't on a Mac as its folder has them, from the save to the restore on a new Mac: what has another name by
now, kitroll itself, and what mas doesn't list."""

import os
from collections.abc import Callable
from pathlib import Path

import pytest
from bundles import install
from macs import URL, GitHub, Machine

from kitroll import waiting

Capture = pytest.CaptureFixture[str]
KITROLL = 'uv "kitroll", source: "git+https://github.com/seanmccu/kitroll@{}"'
NOTES = 'mas "Notes", id: 123'
YES = "y\ny\n"  # to the restore, and to whether somebody is signed in to the App Store
# As docker, which is docker-desktop now, and annie, which is lux
RENAMED = [
    ('cask "viewer"', 'cask "viewer-desktop"'),
    ('brew "tool", link: true', 'brew "new-tool", link: true'),
    (NOTES, 'mas "Notes: Write More", id: 123'),
]


@pytest.fixture
def github(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> GitHub:
    return GitHub(tmp_path, monkeypatch)


@pytest.fixture
def desktop(github: GitHub, capsys: Capture) -> Machine:
    """A Mac that is set up, with nothing of its own."""
    mac = Machine(github, "desktop")
    assert mac.run("add", URL, "--name", "desktop", "--no-confirm") == 0
    capsys.readouterr()
    return mac


@pytest.fixture(autouse=True)
def programs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Puts what Homebrew asks for its list on the PATH, whatever is installed on this computer. Without it, kitroll
    can't tell what is gone."""
    (tmp_path / "bin").mkdir()
    for name in ("mas", "uv"):
        (tmp_path / "bin" / name).touch(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path / 'bin'}{os.pathsep}{os.environ['PATH']}")


@pytest.fixture
def wipe(github: GitHub, desktop: Machine, capsys: Capture) -> Callable[..., Machine]:
    """Saves these lines on the desktop, and gives it back as it is after it was wiped, before its first restore."""

    def wipe(*lines: str) -> Machine:
        desktop.brew.here = lines
        assert desktop.run("save", "--no-confirm") == 0
        mac = Machine(github, "new")
        mac.name, mac.folder = "desktop", mac.home.repo / "machines/desktop"
        mac.take_over()
        capsys.readouterr()
        return mac

    return wipe


def nothing_left(mac: Machine, capsys: Capture) -> None:
    capsys.readouterr()
    assert mac.run("save", "--no-confirm") == mac.run("restore", "--no-confirm") == mac.run("checklist") == 0
    shown = capsys.readouterr().out
    assert shown.startswith("==> Nothing to save\n==> Nothing to restore\n") and "Step" not in shown, shown
    assert waiting.read(mac.home.waiting) == {}


@pytest.mark.parametrize(("old", "new"), RENAMED, ids=["cask", "brew", "mas"])
def test_what_has_another_name_by_now_is_done_after_one_restore(
    old: str, new: str, wipe: Callable[..., Machine], github: GitHub, capsys: Capture
) -> None:
    """Homebrew installs it by its old name, and lists it by its new one."""
    mac = wipe(old)
    mac.brew.renames(old, new)
    assert mac.run("restore", typed=YES) == 0, capsys.readouterr().out
    assert mac.brew.here == [new]
    nothing_left(mac, capsys)
    assert github.files("desktop")["Brewfile"] == f"{old}\n"
    # Once it is gone, it is gone by the name that the folder has
    mac.brew.here = []
    assert mac.run("save", "--no-confirm") == 0 and "Brewfile" not in github.files("desktop")


@pytest.mark.parametrize(("old", "new"), RENAMED, ids=["cask", "brew", "mas"])
def test_a_folder_with_both_names_is_done_too(
    old: str, new: str, wipe: Callable[..., Machine], capsys: Capture
) -> None:
    """One can come from another Mac, with kitroll compare."""
    mac = wipe(*sorted([old, new]))
    mac.brew.renames(old, new)
    assert mac.run("restore", typed=YES) == 0, capsys.readouterr().out
    nothing_left(mac, capsys)


def test_what_waits_by_its_old_name_stays_in_the_repo(
    wipe: Callable[..., Machine], github: GitHub, capsys: Capture
) -> None:
    """Homebrew's file has the new name only after the restore that couldn't install it."""
    mac = wipe('cask "broken"')
    mac.brew.renames('cask "broken"', 'cask "broken-desktop"')
    assert mac.run("restore", "--no-confirm") == 1
    assert mac.run("save", "--no-confirm") == 0
    assert github.files("desktop")["Brewfile"] == 'cask "broken"\n'
    assert (waiting.read(mac.home.waiting) or {}).keys() == {"cask broken"}


def test_a_change_to_what_has_another_name_is_saved_by_the_old_one(
    wipe: Callable[..., Machine], github: GitHub
) -> None:
    mac = wipe('cask "viewer"')
    mac.brew.renames('cask "viewer"', 'cask "viewer-desktop"')
    assert mac.run("restore", "--no-confirm") == 0
    mac.brew.here = ['cask "viewer-desktop", pin: true']
    assert mac.run("save", "--no-confirm") == 0
    assert github.files("desktop")["Brewfile"] == 'cask "viewer", pin: true\n'


def test_compare_finds_what_another_mac_has_by_its_old_name(
    github: GitHub, desktop: Machine, wipe: Callable[..., Machine], capsys: Capture
) -> None:
    mac = wipe('cask "viewer"')
    mac.brew.renames('cask "viewer"', 'cask "viewer-desktop"')
    assert mac.run("restore", "--no-confirm") == 0
    laptop = Machine(github, "laptop")
    laptop.brew.renames('cask "viewer"', 'cask "viewer-desktop"')
    laptop.brew.run([*"brew bundle check --install --no-upgrade --file=-".split()], input=b'cask "viewer"\n')
    assert laptop.run("add", URL, "--name", "laptop", "--no-confirm") == 0
    assert github.files("laptop")["Brewfile"] == 'cask "viewer-desktop"\n'
    capsys.readouterr()
    assert laptop.run("compare", "desktop") == 0
    assert "viewer" not in capsys.readouterr().out


def test_kitroll_itself_is_neither_saved_nor_installed(
    wipe: Callable[..., Machine], github: GitHub, capsys: Capture
) -> None:
    """setup.sh has just installed the newest one, and that runs the restore."""
    mac = wipe('uv "ruff"', KITROLL.format("a" * 40))
    assert github.files("desktop")["Brewfile"] == 'uv "ruff"\n'
    # As from a kitroll that still saved it
    github.edit("machines/desktop/Brewfile", f'uv "ruff"\n{KITROLL.format("a" * 40)}\n')
    mac.brew.here = [KITROLL.format("b" * 40)]
    assert mac.run("restore", "--no-confirm") == 0
    assert mac.brew.asked == ['uv "ruff"'], capsys.readouterr().out
    nothing_left(mac, capsys)


@pytest.mark.parametrize("listed", [[], ['mas "Other", id: 456']], ids=["nothing", "only another"])
def test_an_app_store_app_that_mas_doesnt_list_yet_isnt_taken_for_gone(
    listed: list[str], github: GitHub, desktop: Machine, capsys: Capture
) -> None:
    """mas asks Spotlight. What has no entry there it leaves out, and ends with 0. It has macOS index that then, which
    goes on after mas has ended."""
    app = install(desktop.applications, "Notes", "com.example.notes", from_app_store=True)
    desktop.brew.here = [NOTES, *listed]
    assert desktop.run("save", "--no-confirm") == 0
    before = github.files("desktop")["Brewfile"]
    desktop.brew.here = listed
    capsys.readouterr()
    assert desktop.run("save", "--no-confirm") == 0
    assert "    mas Notes: mas doesn't list it" in capsys.readouterr().out
    assert github.files("desktop")["Brewfile"] == before and waiting.read(desktop.home.waiting) == {}
    # Without the app, it is gone for sure
    app.rename(desktop.user / "Notes.app")
    assert desktop.run("save", "--no-confirm") == 0
    assert NOTES not in github.files("desktop").get("Brewfile", "")


def test_one_by_another_name_waits_if_mas_lists_nothing(github: GitHub, desktop: Machine) -> None:
    """One of Apple's own shows it too, since mas lists those."""
    install(desktop.applications, "Pages", "com.apple.pages", from_app_store=True)
    desktop.brew.here = [NOTES]
    assert desktop.run("save", "--no-confirm") == 0
    desktop.brew.here = []
    assert desktop.run("save", "--no-confirm") == 0
    assert github.files("desktop")["Brewfile"] == f"{NOTES}\n"
