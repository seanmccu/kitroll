"""The apps that run, and quitting one while its settings are changed."""

import signal
from collections.abc import Callable
from pathlib import Path

import pytest
from bundles import install
from desktop import SHELL, Desktop

from kitroll import running
from kitroll.errors import KitrollError
from kitroll.runner import CommandFailed, SubprocessRunner
from kitroll.running import QUIT_SECONDS, NotStarted, closed

VIEWER, EDITOR = "com.example.viewer", "com.example.editor"


@pytest.fixture
def desktop(monkeypatch: pytest.MonkeyPatch) -> Desktop:
    desktop = Desktop()
    monkeypatch.setattr(running, "time", desktop)
    monkeypatch.delenv(running.STARTED_BY, raising=False)  # this may run in an app
    return desktop


@pytest.fixture
def viewer(desktop: Desktop, tmp_path: Path) -> Path:
    """An app that runs."""
    path = install(tmp_path, "Viewer", VIEWER)
    desktop.start(path)
    return path


def press_ctrl_c() -> None:
    signal.raise_signal(signal.SIGINT)


@pytest.mark.parametrize("program", ["defaults", "env", "killall", "open", "osascript"])
def test_no_test_can_change_a_setting_or_quit_or_start_an_app(program: str) -> None:
    with pytest.raises(CommandFailed) as error:
        SubprocessRunner().run([program])
    assert error.value.unlogged == f":\nno test may run {program}"


# running


def test_every_app_that_runs_is_listed_for_each_time(desktop: Desktop, viewer: Path, tmp_path: Path) -> None:
    again = desktop.start(viewer)
    editor = desktop.start(install(tmp_path, "Editor", EDITOR))
    apps = running.running(desktop)
    assert [(app.identifier, app.name, app.path) for app in apps] == [
        (VIEWER, "Viewer", viewer),
        (VIEWER, "Viewer", viewer),
        (EDITOR, "Editor", editor.path),
    ]
    assert [app.process for app in apps][1:] == [again.process, editor.process]


def in_the_app(desktop: Desktop, viewer: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A process can show another name than its program's."""
    app = desktop.copies[0].process
    desktop.processes |= {SHELL: (app, "-zsh"), app: (1, "viewer")}


def in_a_helper(desktop: Desktop, viewer: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The app starts it through macOS, so the app itself isn't among kitroll's parents."""
    desktop.processes |= {SHELL: (700, "-zsh"), 700: (1, f"{viewer}/Contents/Helpers/Shells.app/Contents/MacOS/Shells")}


def in_what_the_app_left(desktop: Desktop, viewer: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Some terminals start shells from a program outside the app, which goes on without it."""
    monkeypatch.setenv(running.STARTED_BY, VIEWER)


Where = Callable[[Desktop, Path, pytest.MonkeyPatch], None]


@pytest.mark.parametrize("where", [in_the_app, in_a_helper, in_what_the_app_left])
def test_the_app_that_kitroll_runs_in_is_never_quit(
    where: Where, desktop: Desktop, viewer: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    desktop.start(install(tmp_path, "Editor", EDITOR))
    where(desktop, viewer, monkeypatch)
    assert [app.has_kitroll for app in running.running(desktop)] == [True, False]
    with pytest.raises(KitrollError, match="^kitroll runs in Viewer, so it can't quit it"), closed(desktop, VIEWER):
        pytest.fail("its settings may not be changed")
    assert desktop.running[0] == viewer and desktop.started == []


def test_over_ssh_kitroll_runs_in_no_app(desktop: Desktop, viewer: Path) -> None:
    assert [app.has_kitroll for app in running.running(desktop)] == [False]


# closed


@pytest.mark.parametrize("seconds", [0.0, QUIT_SECONDS - 1.0])
def test_an_app_is_closed_while_its_settings_change(seconds: float, desktop: Desktop, viewer: Path) -> None:
    """Also if it takes a while to save what it has open."""
    desktop.quits_after[viewer] = seconds
    with closed(desktop, VIEWER):
        assert desktop.running == [] and desktop.now >= seconds
    assert desktop.running == [viewer] and desktop.started == [viewer]


def test_an_app_that_doesnt_run_isnt_started(desktop: Desktop, viewer: Path) -> None:
    with closed(desktop, EDITOR):
        assert desktop.running == [viewer]
    assert desktop.running == [viewer] and desktop.started == []


def test_an_app_that_may_not_be_quit_goes_on(desktop: Desktop, viewer: Path) -> None:
    with (
        pytest.raises(KitrollError, match="^Viewer is running, and wasn't yet"),
        closed(desktop, VIEWER, may_quit=False),
    ):
        pytest.fail("its settings may not be changed")
    assert desktop.running == [viewer] and desktop.started == []
    with closed(desktop, EDITOR, may_quit=False):  # it doesn't run
        pass


def test_every_copy_is_quit_and_one_from_each_place_is_started(desktop: Desktop, viewer: Path, tmp_path: Path) -> None:
    other = desktop.start(install(tmp_path / "Other", "Viewer", VIEWER)).path
    desktop.start(viewer)
    with closed(desktop, VIEWER):
        assert desktop.running == []
    assert sorted(desktop.running) == sorted([viewer, other])


def test_an_app_that_asks_something_goes_on_and_is_left_alone(desktop: Desktop, viewer: Path, tmp_path: Path) -> None:
    """The other copy of it, which did quit, comes back."""
    other = desktop.start(install(tmp_path / "Other", "Viewer", VIEWER)).path
    asking = desktop.copies[0]
    desktop.quits_after[viewer] = None
    with pytest.raises(KitrollError, match="^Viewer didn't quit within 60 s.* Quit it yourself"):
        with closed(desktop, VIEWER):
            pytest.fail("its settings may not be changed")
    assert desktop.copies[0] is asking and desktop.running == [viewer, other] and desktop.started == [other]


def test_an_app_that_something_starts_again_at_once_isnt_closed(desktop: Desktop, viewer: Path) -> None:
    desktop.comes_back = {viewer}
    with pytest.raises(KitrollError, match="something starts it again at once"), closed(desktop, VIEWER):
        pytest.fail("its settings may not be changed")
    assert desktop.running == [viewer]


def test_an_app_that_is_gone_from_the_disk_isnt_quit(desktop: Desktop, viewer: Path) -> None:
    """As after an update that moved it. It couldn't be started again."""
    viewer.rename(viewer.with_name("Moved.app"))
    with pytest.raises(KitrollError, match="which isn't there any more"), closed(desktop, VIEWER):
        pytest.fail("its settings may not be changed")
    assert desktop.running == [viewer]


@pytest.mark.parametrize("error", [KitrollError("no"), OSError("no"), ValueError("no")])
def test_an_app_comes_back_after_an_error(error: Exception, desktop: Desktop, viewer: Path) -> None:
    with pytest.raises(type(error)) as raised, closed(desktop, VIEWER):
        raise error
    assert raised.value is error and desktop.running == [viewer]


@pytest.mark.parametrize("when", ["while it quits", "while its settings change"])
def test_an_app_comes_back_after_ctrl_c(when: str, desktop: Desktop, viewer: Path) -> None:
    """kitroll stops only then, also if a program that it ran failed because of the Ctrl+C."""
    before = signal.getsignal(signal.SIGINT)
    desktop.quits_after[viewer] = 3.0
    if when == "while it quits":
        desktop.while_waiting = press_ctrl_c
    with pytest.raises(KeyboardInterrupt) as stopped, closed(desktop, VIEWER):
        if when != "while it quits":
            press_ctrl_c()
            raise KitrollError("defaults failed (exit 130)")
    desktop.now += QUIT_SECONDS  # it was still quitting, if kitroll didn't wait for that
    assert str(stopped.value) == "" and desktop.running == [viewer]
    assert signal.getsignal(signal.SIGINT) == before


def test_starting_an_app_is_tried_again(desktop: Desktop, viewer: Path) -> None:
    desktop.refuses[viewer] = 2
    with closed(desktop, VIEWER):
        pass
    assert desktop.running == [viewer] and desktop.started == [viewer] * 3


def test_an_app_that_crashes_as_it_starts_isnt_taken_for_one_that_runs(desktop: Desktop, viewer: Path) -> None:
    """open says nothing about that, and the app is there for a moment."""
    desktop.crashes = {viewer}
    with pytest.raises(NotStarted), closed(desktop, VIEWER):
        pass


def test_an_app_that_cant_be_started_again_is_an_error_that_says_how(desktop: Desktop, viewer: Path) -> None:
    desktop.refuses[viewer] = 1000
    with pytest.raises(NotStarted) as error, closed(desktop, VIEWER):
        pass
    how = f"Viewer isn't running any more: kitroll quit it, and couldn't start it again. Start it with: open {viewer}"
    assert str(error.value) == how

    for reason, first in (
        (KitrollError("defaults failed (exit 1)"), "defaults failed (exit 1). "),
        (ValueError("made-up-5ecret"), ""),  # it isn't known what is in that
    ):
        desktop.start(viewer)
        with pytest.raises(NotStarted) as error, closed(desktop, VIEWER):
            raise reason
        assert str(error.value) == f"{first}{how}"

    desktop.start(viewer)
    with pytest.raises(KeyboardInterrupt) as stopped, closed(desktop, VIEWER):
        press_ctrl_c()
    assert str(stopped.value) == how


def test_an_app_is_started_again_when_nothing_says_what_runs(desktop: Desktop, viewer: Path) -> None:
    desktop.breaks_after_quit = True
    with (
        pytest.raises(NotStarted, match=r"^osascript failed \(exit 1\)\. Viewer isn't running"),
        closed(desktop, VIEWER),
    ):
        pytest.fail("its settings may not be changed")
    assert viewer in desktop.running


def test_the_log_says_which_app_was_quit_and_started(desktop: Desktop, viewer: Path, logged: Callable[[], str]) -> None:
    with closed(desktop, VIEWER):
        pass
    quit, started = logged().splitlines()
    assert quit.endswith(f" INFO quitting {viewer}") and started.endswith(f" INFO starting {viewer}")
