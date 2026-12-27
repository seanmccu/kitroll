"""Tests of lines in a Brewfile with a sign-in in an address, such as a password. It never gets in the
settings repo, the log or on the screen. All of them are made up."""

from pathlib import Path

import pytest
from brew import TOKEN, Brew
from macs import URL, GitHub, Machine

from kitroll.apps import Apps
from kitroll.compare import compare, restore
from kitroll.machine_file import MachineFile

Capture = pytest.CaptureFixture[str]
BREWFILE = "machines/desktop/Brewfile"
PASSWORD = "made-up-word"
SECRET = f'tap "you/tap", "https://you:{PASSWORD}@example.com/you/tap.git"'
CLEAN = 'tap "you/tap", "https://example.com/you/tap.git"'
REFERENCE = f'#{{ENV.fetch("{TOKEN}")}}'
WITH_TOKEN = f'tap "you/private", "https://you:{REFERENCE}@github.com/you/homebrew-private"'


@pytest.fixture
def github(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> GitHub:
    monkeypatch.delenv(TOKEN, raising=False)
    return GitHub(tmp_path, monkeypatch)


@pytest.fixture
def desktop(github: GitHub, capsys: Capture) -> Machine:
    mac = Machine(github, "desktop")
    assert mac.run("add", URL, "--name", "desktop", "--no-confirm") == 0
    capsys.readouterr()
    return mac


def output(mac: Machine, capsys: Capture) -> str:
    """What was on the screen, after a look for the password there and in the log."""
    printed = capsys.readouterr()
    text = printed.out + printed.err + mac.screen.getvalue()
    assert PASSWORD not in text and PASSWORD not in mac.log()
    return text


@pytest.mark.parametrize(
    ("address", "saved"),
    [
        ("https://you:made-up@example.com/you/tap.git", False),
        ("http://you:made-up@example.com/you/tap.git", False),
        ("https://made-up@example.com/you/tap.git", False),  # it can be a token
        ("ssh://you:made-up@example.com/you/tap.git", False),
        (f"https://{REFERENCE}:made-up@example.com/you/tap.git", False),
        ("https://example.com/you/tap.git", True),
        ("https://example.com/@you/tap", True),
        ("git@example.com:you/tap.git", True),
        ("ssh://git@example.com:22/you/tap.git", True),
        (f"https://{REFERENCE}@github.com/you/homebrew-tap", True),
        (f"https://you:{REFERENCE}@github.com/you/homebrew-tap", True),
        (f"https://{REFERENCE}:x-oauth-basic@github.com/you/homebrew-tap", True),
    ],
)
def test_only_an_address_without_a_sign_in_is_saved(address: str, saved: bool, tmp_path: Path) -> None:
    brew = Brew(tmp_path)
    brew.here = [f'tap "you/tap", "{address}", trusted: true']
    part = Apps(tmp_path, brew, MachineFile(), list)
    items = part.read()
    assert [item.shown for item in items] == ([f'"{address}", trusted: true'] if saved else [])
    assert part.gaps().keys() == (set() if saved else {"tap you/tap"})


@pytest.mark.parametrize(
    ("name", "line"),
    [
        ("cargo tool", 'cargo "tool", source: "https://you:made-up@example.com/you/tool?tag=v1"'),
        ("uv tool", 'uv "tool", source: "git+https://you:made-up@example.com/you/tool"'),
        ("uv tool", 'uv "tool", source: "https://made-up@example.com/tool.zip"'),
        (
            "uv tool",
            'uv "tool", with: ["one", "two @ git+https://you:made-up@example.com/two"], source: "git+https://a.b/c"',
        ),
        ("uv tool @ https://***@example.com/x", 'uv "tool @ https://made-up@example.com/x"'),
        ("npm https://***@example.com/x", 'npm "https://you:made-up@example.com/x"'),
    ],
)
def test_a_sign_in_is_seen_in_every_kind_of_line(name: str, line: str, tmp_path: Path) -> None:
    brew = Brew(tmp_path)
    brew.here = [line]
    part = Apps(tmp_path, brew, MachineFile(), list)
    assert part.read() == []
    assert part.gaps() == {
        name: "its address has a sign-in in it, which can be a secret, so that isn't saved. Let git sign in by itself, "
        "and install it again from the address without it"
    }
    (tmp_path / "Brewfile").write_text(f"{line}\n")
    (item,) = part.load(tmp_path)
    assert item.to_remove and item.step and item.step.todo == f"install {name.partition(' ')[2]} yourself"
    assert "made-up" not in f"{item.name}{item.shown}{item.step.text}"


@pytest.mark.parametrize(
    "line",
    [
        'cargo "tool", source: "ssh://git@example.com/you/tool"',
        'npm "@you/tool"',
        'uv "tool", source: "git+ssh://git@example.com/you/tool@v1"',
        'uv "tool", with: ["one @ https://example.com", "two @ https://example.com/two@1"]',
    ],
)
def test_an_at_sign_elsewhere_is_no_sign_in(line: str, tmp_path: Path) -> None:
    brew = Brew(tmp_path)
    brew.here = [line]
    part = Apps(tmp_path, brew, MachineFile(), list)
    assert [item.value for item in part.read()] == [line] and part.gaps() == {}


def test_kitroll_itself_isnt_named_but_a_password_with_it_leaves_the_repo(
    github: GitHub, desktop: Machine, capsys: Capture
) -> None:
    line = f'uv "kitroll", source: "git+https://you:{PASSWORD}@example.com/you/kitroll"'
    desktop.brew.here = [line]
    assert desktop.run("status") == 0
    assert "kitroll:" not in output(desktop, capsys)
    github.edit(BREWFILE, f"{line}\n")
    assert desktop.run("save", "--no-confirm") == 0
    output(desktop, capsys)
    assert "Brewfile" not in github.files("desktop")


def test_a_tap_with_a_password_is_left_out_and_status_says_what_to_do(
    github: GitHub, desktop: Machine, capsys: Capture
) -> None:
    desktop.brew.here = ['cask "viewer"', SECRET]
    assert desktop.run("save", "--no-confirm") == 0
    output(desktop, capsys)
    assert github.files("desktop")["Brewfile"] == 'cask "viewer"\n'
    assert desktop.run("status") == 0
    assert (
        "    !! tap you/tap: its address has a sign-in in it, which can be a secret, so that isn't saved. Let git sign "
        'in by itself, and set the address without it: git -C "$(brew --repository you/tap)" remote set-url origin '
        "<address>\n"
    ) in output(desktop, capsys)


def test_a_tap_that_the_repo_has_without_the_password_stays(github: GitHub, desktop: Machine, capsys: Capture) -> None:
    desktop.brew.here = [CLEAN]
    assert desktop.run("save", "--no-confirm") == 0
    desktop.brew.here = [SECRET]
    assert desktop.run("save", "--no-confirm") == 0
    assert desktop.run("restore", "--no-confirm") == 0
    shown = output(desktop, capsys)
    assert "==> Nothing to save\n" in shown and "==> Nothing to restore\n" in shown
    assert github.files("desktop")["Brewfile"] == f"{CLEAN}\n" and desktop.brew.asked == []
    assert desktop.run("status") == 0
    assert "!! tap you/tap: its address has a sign-in" in output(desktop, capsys)


@pytest.mark.parametrize("here", [[SECRET], []], ids=["here", "not here"])
def test_a_password_that_was_saved_before_isnt_restored_and_leaves_with_the_next_save(
    here: list[str], github: GitHub, desktop: Machine, capsys: Capture
) -> None:
    """Also if this Mac never got the tap, so that it would wait for a restore otherwise."""
    github.edit(BREWFILE, f'cask "viewer"\n{SECRET}\n')
    desktop.brew.here = here
    assert desktop.run("restore", "--no-confirm") == 0
    assert "==> To restore\n    cask viewer: new\n==> Changing this Mac" in output(desktop, capsys)
    assert desktop.brew.asked == ['cask "viewer"']
    assert desktop.run("checklist") == 0
    shown = output(desktop, capsys)
    assert "tap you/tap yourself" in shown and '"https://***@example.com/you/tap.git"' in shown

    assert desktop.run("save", "--no-confirm") == 0
    assert "    tap you/tap: gone\n" in output(desktop, capsys)
    assert github.files("desktop")["Brewfile"] == 'cask "viewer"\n'


def test_what_a_person_has_to_add_replaces_nothing_so_a_backup_isnt_asked_for_it(tmp_path: Path) -> None:
    """The tap is on this Mac by another address. A restore leaves that, so it isn't something to back up."""
    folder, brew = tmp_path / "folder", Brew(tmp_path)
    folder.mkdir()
    (folder / "Brewfile").write_text(f'cask "viewer"\n{SECRET}\n')
    brew.here = [CLEAN]
    found = compare([Apps(tmp_path, brew, MachineFile(), list)], folder, [], None)
    kept: list[str] = []
    done: list[str] = []
    restore(
        found,
        tmp_path / "waiting.json",
        lambda _, items: kept.extend(item.name for item in items),
        lambda result: done.append(result.name),
    )
    assert kept == done == ["cask viewer"]
    assert sorted(brew.here) == ['cask "viewer"', CLEAN]


def test_another_mac_doesnt_get_a_password_with_compare(github: GitHub, desktop: Machine, capsys: Capture) -> None:
    laptop = Machine(github, "laptop")
    assert laptop.run("add", URL, "--name", "laptop", "--no-confirm") == 0
    github.edit(BREWFILE, f'cask "viewer"\n{SECRET}\n')
    capsys.readouterr()
    assert laptop.run("compare", "desktop") == 0
    shown = output(laptop, capsys)
    assert "cask viewer" in shown and "you/tap" not in shown
    assert laptop.run("compare", "desktop", "--take", "tap you/tap") == 1
    assert "nothing was taken: tap you/tap may have a secret in it, and the next save of desktop" in output(
        laptop, capsys
    )
    assert laptop.run("compare", "desktop", "--take", "cask viewer") == 0
    assert github.files("laptop")["Brewfile"] == 'cask "viewer"\n'


def test_a_line_that_kitroll_doesnt_take_is_shown_without_the_password(
    github: GitHub, desktop: Machine, capsys: Capture
) -> None:
    github.edit(BREWFILE, f"{SECRET}, force: true\n")
    assert desktop.run("restore", "--no-confirm") == 0
    assert desktop.run("status") == 0
    assert 'dump writes: tap "you/tap", "https://***@example.com/you/tap.git", force: true\n' in output(desktop, capsys)
    desktop.brew.here = [f"{SECRET}, force: true"]
    assert desktop.run("save", "--no-confirm") == 1
    assert "kitroll doesn't understand line 1" in output(desktop, capsys)


def test_what_homebrew_says_about_a_tap_is_shown_without_the_password(tmp_path: Path) -> None:
    brew = Brew(tmp_path)
    brew.prints = f"Error: Failure while cloning broken: https://you:{PASSWORD}@example.com/you/broken.git\n"
    part = Apps(tmp_path, brew, MachineFile(), list)
    (tmp_path / "Brewfile").write_text('tap "you/broken"\n')
    (result,) = part.restore(part.load(tmp_path))
    assert result.problem and result.problem.unlogged == (
        ":\nError: Failure while cloning broken: https://***@example.com/you/broken.git"
    )


def test_without_the_token_only_the_tap_that_needs_it_waits(
    github: GitHub, desktop: Machine, monkeypatch: pytest.MonkeyPatch, capsys: Capture
) -> None:
    """Homebrew reads none of the lines then. It installs all with the token, which can also be in its own brew.env."""
    github.edit(BREWFILE, f'cask "viewer"\n{WITH_TOKEN}\n')
    assert desktop.run("restore", "--no-confirm") == 1
    shown = output(desktop, capsys)
    why = f"its address has {TOKEN} in it, and that isn't set here. Homebrew needs it to get this tap"
    assert (
        f"    ok cask viewer\n==> Failed, and waiting for the next restore\n    FAIL tap you/private: {why}\n" in shown
    )
    assert desktop.brew.here == ['cask "viewer"']
    assert desktop.run("status") == 0
    assert f"tap you/private: {why}" in output(desktop, capsys)

    monkeypatch.setenv(TOKEN, "made-up")
    assert desktop.run("restore", "--no-confirm") == 0
    assert desktop.brew.here == ['cask "viewer"', WITH_TOKEN]
