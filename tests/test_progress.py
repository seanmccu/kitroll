"""The line that says what kitroll is doing."""

import re
import threading
import time

import pytest
from terminal import Terminal

from kitroll import progress
from kitroll.progress import Progress, duration


@pytest.fixture
def at_once(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(progress, "DELAY_SECONDS", 0)


class Watched(Terminal):
    """A terminal that says when something was written to it."""

    def __init__(self) -> None:
        super().__init__()
        self.written = threading.Event()

    def write(self, text: str) -> int:
        count = super().write(text)
        self.written.set()
        return count


def test_work_that_is_done_soon_shows_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(progress, "DELAY_SECONDS", 3600)
    terminal = Terminal()
    line = Progress(terminal)
    with line.show("pulling"):
        line.step("pushing")
    assert terminal.getvalue() == ""


def test_a_step_that_takes_long_appears_by_itself(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(progress, "DELAY_SECONDS", 0.05)
    terminal = Watched()
    with Progress(terminal).show("pulling"):
        assert terminal.written.wait(10)
        assert re.fullmatch(r"kitroll: pulling\.\.\. \d+s", terminal.screen())
    assert terminal.screen() == ""


def test_the_time_goes_on_during_one_step(at_once: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(progress, "REDRAW_SECONDS", 0.01)
    terminal = Watched()
    line = Progress(terminal)
    with line.show("pulling"):
        with line.hidden():
            terminal.written.clear()
            line._start -= 72
        assert terminal.written.wait(10)
        with line.hidden():
            pass
    assert re.search(r"\rkitroll: pulling\.\.\. 1m \d+s", terminal.getvalue())


def test_the_time_starts_again_with_other_work(at_once: None) -> None:
    terminal = Terminal()
    line = Progress(terminal)
    with line.show("pulling"):
        line._start -= 72
    with line.show("pushing"):
        assert re.fullmatch(r"kitroll: pushing\.\.\. \ds", terminal.screen())


def test_a_shorter_step_covers_a_longer_one_and_nothing_stays(at_once: None) -> None:
    terminal = Terminal()
    line = Progress(terminal)
    with line.show("pulling the settings repo"):
        line.step("saving")
        assert re.fullmatch(r"kitroll: saving\.\.\. \d+s", terminal.screen())
    assert terminal.steps() == ["pulling the settings repo", "saving"]
    assert terminal.screen() == ""


def test_a_still_line_is_drawn_once_and_leaves_a_password_question_alone(
    at_once: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(progress, "REDRAW_SECONDS", 0.001)
    terminal = Terminal()
    with Progress(terminal).show("restoring", still=True):
        terminal.write("Password:")
        time.sleep(0.05)
        assert terminal.screen() == "kitroll: restoring... Password:"
        terminal.write("\n")
    assert terminal.screen() == "kitroll: restoring... Password:"


def test_it_is_gone_after_ctrl_c_too(at_once: None) -> None:
    terminal = Terminal()
    with pytest.raises(KeyboardInterrupt), Progress(terminal).show("pulling"):
        raise KeyboardInterrupt
    assert terminal.steps() == ["pulling"]
    assert terminal.screen() == ""


def test_what_is_printed_while_it_is_hidden_gets_a_line_of_its_own(at_once: None) -> None:
    terminal = Terminal()
    line = Progress(terminal)
    with line.show("a long first step"):
        with line.hidden():
            print("news", file=terminal)
        line.step("next")
        assert re.fullmatch(r"news\nkitroll: next\.\.\. \d+s", terminal.screen())


def test_a_line_never_wraps(at_once: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(progress, "_width", lambda _: 20)
    terminal = Terminal()
    with Progress(terminal).show("pulling the settings repo"):
        assert terminal.screen() == "kitroll: pulling th"


def test_a_terminal_that_is_gone_doesnt_stop_the_work(at_once: None) -> None:
    class Gone(Terminal):
        def write(self, text: str) -> int:
            raise OSError("gone")

    line = Progress(Gone())
    with line.show("pulling"):
        line.step("pushing")


@pytest.mark.parametrize(("seconds", "shown"), [(0.9, "0s"), (59.9, "59s"), (60, "1m 0s"), (754, "12m 34s")])
def test_the_time(seconds: float, shown: str) -> None:
    assert duration(seconds) == shown
