"""Asking the user something, with a stand-in for the terminal."""

import re
import time
from collections.abc import Callable

import pytest
from terminal import Terminal

from kitroll import progress
from kitroll.asking import Asker
from kitroll.errors import KitrollError
from kitroll.progress import Progress

NAME = "What is this Mac called?"


def asker(typed: str | None, screen: Terminal) -> Asker:
    """One whose user types this, and sees the question on the screen. With None, nobody is there."""
    return Asker(None if typed is None else Terminal(typed), screen.write, Progress(None))


@pytest.mark.parametrize(
    ("typed", "answer"),
    [("y\n", True), ("YES\n", True), (" yes \n", True), ("\n", False), ("n\n", False), ("No\n", False)],
)
def test_only_a_clear_yes_is_one(typed: str, answer: bool) -> None:
    screen = Terminal()
    assert asker(typed, screen).yes("Save this?", "--yes") is answer
    assert screen.getvalue() == "Save this? [y/N] "


def test_an_answer_that_is_neither_yes_nor_no_is_asked_again() -> None:
    screen = Terminal()
    assert asker("sure\ny\n", screen).yes("Save this?", "--yes")
    assert screen.getvalue() == "Save this? [y/N] " * 2


@pytest.mark.parametrize(("typed", "answer"), [("\n", "desktop"), ("  \n", "desktop"), (" laptop \n", "laptop")])
def test_return_takes_the_default(typed: str, answer: str) -> None:
    screen = Terminal()
    assert asker(typed, screen).text(NAME, "desktop", "--name") == answer
    assert screen.getvalue() == f"{NAME} [desktop] "


def test_without_an_answer_the_error_names_the_option() -> None:
    """Nobody is there, or the user presses Ctrl+D."""
    for typed, shown in ((None, ""), ("", f"{NAME} [desktop] \n")):
        screen = Terminal()
        with pytest.raises(KitrollError) as error:
            asker(typed, screen).text(NAME, "desktop", "--name")
        assert str(error.value) == (
            f'nothing was changed: "{NAME}" needs an answer. Give it at a terminal and without --quiet, or with --name'
        )
        assert screen.getvalue() == shown
        with pytest.raises(KitrollError, match="^nothing was changed: .* or with --yes$"):
            asker(typed, screen).yes("Save this?", "--yes")


def test_what_comes_after_ctrl_c_gets_a_line_of_its_own(monkeypatch: pytest.MonkeyPatch) -> None:
    def stop() -> str:
        raise KeyboardInterrupt

    user, screen = Terminal(), Terminal()
    monkeypatch.setattr(user, "readline", stop)
    with pytest.raises(KeyboardInterrupt):
        Asker(user, screen.write, Progress(None)).yes("Save this?", "--yes")
    assert screen.getvalue() == "Save this? [y/N] \n"


def test_the_progress_stays_away_until_there_is_an_answer(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(progress, "DELAY_SECONDS", 0)
    monkeypatch.setattr(progress, "REDRAW_SECONDS", 0.01)

    def think() -> str:
        time.sleep(0.2)
        assert screen.screen() == "Save this? [y/N]"
        return "y\n"

    user, screen = Terminal(), Terminal()
    monkeypatch.setattr(user, "readline", think)
    line = Progress(screen)
    with line.show("looking at this Mac"):
        assert re.fullmatch(r"kitroll: looking at this Mac\.\.\. \d+s", screen.screen())
        assert Asker(user, screen.write, line).yes("Save this?", "--yes")


def test_the_log_has_the_question_and_not_the_answer(logged: Callable[[], str]) -> None:
    assert asker("laptop\n", Terminal()).text(NAME, "desktop", "--name") == "laptop"
    assert logged().endswith(f" INFO asked: {NAME}\n")
    assert "laptop" not in logged() and "desktop" not in logged()
