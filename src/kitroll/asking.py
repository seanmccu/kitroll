"""Asking the user something. It takes a terminal, so every question has an option that a script uses instead."""

import logging
import re
from collections.abc import Callable
from typing import TextIO

from kitroll.errors import KitrollError
from kitroll.progress import Progress

_log = logging.getLogger(__name__)


class Asker:
    """Ask before a change: without an answer, kitroll stops there.

    option is the one to use instead of an answer, such as --no-confirm. The question is logged, so it never has a
    value. The default and the answer aren't."""

    def __init__(self, terminal: TextIO | None, show: Callable[[str], object], progress: Progress) -> None:
        """The answers are read from the terminal. Without one, every question is an error. show prints a question."""
        self._terminal = terminal
        self._show = show
        self._progress = progress

    @property
    def can_ask(self) -> bool:
        """Whether somebody is there to answer, for a command that has something to say without an answer too."""
        return self._terminal is not None

    def check(self, question: str, option: str) -> None:
        """An error if nobody is there to answer this question later on."""
        if self._terminal is None:
            raise _unanswered(question, option)

    def yes(self, question: str, option: str) -> bool:
        """Only a clear yes is one. Return means no."""
        while True:
            answer = self._ask(question, "y/N", option).lower()
            if answer in ("y", "yes"):
                return True
            if answer in ("", "n", "no"):
                return False

    def text(self, question: str, default: str, option: str) -> str:
        """Return takes the default."""
        return self._ask(question, default, option) or default

    def number(self, question: str, last: int, option: str) -> int:
        """One number from a list that starts at 1."""
        while True:
            numbers = _numbers(self._ask(question, f"1-{last}", option), last)
            if numbers and len(numbers) == 1:
                return numbers.pop()

    def numbers(self, question: str, last: int, option: str) -> set[int]:
        """Any numbers from a list that starts at 1. Return means none."""
        while True:
            numbers = _numbers(self._ask(question, "numbers such as 3 5-8, or Return for none", option), last)
            if numbers is not None:
                return numbers

    def _ask(self, question: str, hint: str, option: str) -> str:
        answer = ""
        if self._terminal is not None:
            _log.info(f"asked: {question}", extra={"printed": True})
            with self._progress.hidden():  # until there is an answer, or it would cover the question
                self._show(f"{question} [{hint}] ")
                try:
                    answer = self._terminal.readline()
                finally:
                    if not answer.endswith("\n"):  # Ctrl+D or Ctrl+C: what comes next gets a line of its own
                        self._show("\n")
        if not answer:
            raise _unanswered(question, option)
        return answer.strip()


def _unanswered(question: str, option: str) -> KitrollError:
    return KitrollError(
        f'stopped: "{question}" needs an answer. Give it at a terminal and without --quiet, or use {option}'
    )


def _numbers(answer: str, last: int) -> set[int] | None:
    """The numbers and ranges in an answer, such as 3 5-8, with spaces or commas between them. None if it has anything
    else, or a number that isn't from 1 to last."""
    numbers: set[int] = set()
    for part in answer.replace(",", " ").split():
        found = re.fullmatch(r"([0-9]+)(?:-([0-9]+))?", part)
        if found is None:
            return None
        first, end = int(found[1]), int(found[2] or found[1])
        if not 1 <= first <= end <= last:
            return None
        numbers.update(range(first, end + 1))
    return numbers
