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
    assert asker(typed, screen).yes("Save this?", "--no-confirm") is answer
    assert screen.getvalue() == "Save this? [y/N] "


def test_an_answer_that_is_neither_yes_nor_no_is_asked_again() -> None:
    screen = Terminal()
    assert asker("sure\ny\n", screen).yes("Save this?", "--no-confirm")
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
            f'stopped: "{NAME}" needs an answer. Give it at a terminal and without --quiet, or use --name'
        )
        assert screen.getvalue() == shown
        with pytest.raises(KitrollError, match="^stopped: .* or use --no-confirm$"):
            asker(typed, screen).yes("Save this?", "--no-confirm")


def test_a_question_that_comes_later_can_be_checked_before_anything_is_done() -> None:
    screen = Terminal()
    asker("", screen).check("Restore this?", "--no-confirm")  # somebody is there
    with pytest.raises(KitrollError, match='^stopped: "Restore this\\?" needs an answer.* or use --no-confirm$'):
        asker(None, screen).check("Restore this?", "--no-confirm")
    assert screen.getvalue() == ""


def test_what_comes_after_ctrl_c_gets_a_line_of_its_own(monkeypatch: pytest.MonkeyPatch) -> None:
    def stop() -> str:
        raise KeyboardInterrupt

    user, screen = Terminal(), Terminal()
    monkeypatch.setattr(user, "readline", stop)
    with pytest.raises(KeyboardInterrupt):
        Asker(user, screen.write, Progress(None)).yes("Save this?", "--no-confirm")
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
        assert Asker(user, screen.write, line).yes("Save this?", "--no-confirm")


def test_the_log_has_the_question_and_not_the_answer(logged: Callable[[], str]) -> None:
    assert asker("laptop\n", Terminal()).text(NAME, "desktop", "--name") == "laptop"
    assert logged().endswith(f" INFO asked: {NAME}\n")
    assert "laptop" not in logged() and "desktop" not in logged()


@pytest.mark.parametrize(
    ("typed", "numbers"),
    [
        ("\n", set()),  # Return
        ("3\n", {3}),
        (" 3  5-8 \n", {3, 5, 6, 7, 8}),
        ("3,5-6, 9\n", {3, 5, 6, 9}),
        ("1-9\n", set(range(1, 10))),
        ("4 2-5 3-3\n", {2, 3, 4, 5}),
    ],
)
def test_numbers_and_ranges_are_picked_from_a_list(typed: str, numbers: set[int]) -> None:
    screen = Terminal()
    assert asker(typed, screen).numbers("Which of these?", 9, "--no-confirm") == numbers
    assert screen.getvalue() == "Which of these? [numbers such as 3 5-8, or Return for none] "


@pytest.mark.parametrize(
    "typed", ["0", "10", "3 10", "8-10", "0-2", "8-5", "-3", "3-", "3 - 5", "a", "3 a", "1.5", "³"]
)
def test_an_answer_that_isnt_numbers_from_the_list_is_asked_again(typed: str) -> None:
    """Also if only a part of it is wrong: nothing is picked by half an answer."""
    screen = Terminal()
    assert asker(f"{typed}\n4\n", screen).numbers("Which of these?", 9, "--no-confirm") == {4}
    assert screen.getvalue().count("Which of these?") == 2


def test_a_question_for_numbers_needs_an_answer_and_its_log_doesnt_have_it(logged: Callable[[], str]) -> None:
    for typed in (None, "", "77\n"):  # nobody is there, Ctrl+D, and Ctrl+D after a wrong answer
        with pytest.raises(KitrollError, match="^stopped: .* or use --no-confirm$"):
            asker(typed, Terminal()).numbers("Which of these?", 9, "--no-confirm")
    assert asker("66-68\n", Terminal()).numbers("Which of these?", 99, "--no-confirm") == {66, 67, 68}
    # Without the time, which can have the same digits
    messages = {line.partition(" INFO ")[2] for line in logged().splitlines()}
    assert messages == {"asked: Which of these?"}


HINT = "Return opens it, n is the next step, q stops"


@pytest.mark.parametrize(
    ("typed", "answer"), [("\n", ""), (" \n", ""), ("n\n", "n"), (" Q \n", "q"), ("no\nnq\n5\nn\n", "n")]
)
def test_a_letter_or_only_return_is_asked_again_until_it_is_one(typed: str, answer: str) -> None:
    screen = Terminal()
    assert asker(typed, screen).letter("Open this page?", HINT, "nq", at_end="q") == answer
    assert screen.getvalue() == f"Open this page? [{HINT}] " * typed.count("\n")


def test_a_question_for_a_letter_can_end_without_an_answer(logged: Callable[[], str]) -> None:
    screen = Terminal()
    assert asker("", screen).letter("Open this page?", HINT, "nq", at_end="q") == "q"  # Ctrl+D
    assert screen.getvalue() == f"Open this page? [{HINT}] \n"
    assert logged().endswith(" INFO asked: Open this page?\n")
    assert asker(None, Terminal()).letter("Open this page?", HINT, "nq", at_end="q") == "q"
