"""Tests of what the commands do with a Brewfile that somebody else wrote. Homebrew runs it as Ruby."""

import json
from pathlib import Path

import pytest
from macs import URL, GitHub, Machine

Capture = pytest.CaptureFixture[str]
BREWFILE = "machines/desktop/Brewfile"
STEP = (
    "fix the Brewfile in the settings repo since a Brewfile can run commands, and line 1 isn't one that brew bundle "
    "dump writes"
)


@pytest.fixture
def desktop(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Capture) -> Machine:
    mac = Machine(GitHub(tmp_path, monkeypatch), "desktop")
    assert mac.run("add", URL, "--name", "desktop", "--no-confirm") == 0
    capsys.readouterr()
    return mac


def test_a_line_that_could_run_a_command_never_gets_to_homebrew(desktop: Machine, capsys: Capture) -> None:
    line = 'brew "gh", args: [system("touch /tmp/x").to_s]'
    desktop.github.edit(BREWFILE, f'{line}\ncask "viewer"\n')
    assert desktop.run("restore", "--no-confirm") == 0
    out = capsys.readouterr().out
    assert "==> To restore\n    cask viewer: new\n==> Changing this Mac\n    ok cask viewer\n" in out
    assert desktop.brew.asked == ['cask "viewer"']

    assert desktop.run("status") == 0
    assert f"    Brewfile line 1: {STEP}: {line}\n" in capsys.readouterr().out
    assert desktop.run("checklist") == 0
    out = capsys.readouterr().out
    assert "fix the Brewfile in the settings repo" in out and line in out
    assert desktop.run("status", "--json") == 0
    assert json.loads(capsys.readouterr().out)["waiting"] == [{"name": "Brewfile line 1", "why": STEP}]
    assert "touch /tmp/x" not in desktop.log()

    # A save leaves it to the user too
    desktop.brew.here = ['cask "editor"', 'cask "viewer"']
    assert desktop.run("save", "--no-confirm") == 0
    assert desktop.github.files("desktop")["Brewfile"] == f'{line}\ncask "editor"\ncask "viewer"\n'


def test_what_homebrew_is_told_about_an_item_is_shown_before_a_restore(desktop: Machine, capsys: Capture) -> None:
    """Such as the address of a tap, and that it is trusted: a tap is code. The log doesn't have it."""
    desktop.brew.here = ['tap "you/other"']
    tap = '"https://example.com/you/tap.git", trusted: true'
    desktop.github.edit(BREWFILE, f'tap "you/other", trusted: true\ntap "you/tap", {tap}\n')
    assert desktop.run("restore", typed="n\n") == 0
    shown = capsys.readouterr().out + desktop.screen.getvalue()
    assert f"    tap you/other: changed: trusted: true\n    tap you/tap: new: {tap}\n" in shown
    assert "example.com/you/tap" not in desktop.log() and desktop.brew.asked == []
