"""Asking the user something. It takes a terminal, so every question has an option that answers it for a script."""

import logging
from collections.abc import Callable
from typing import TextIO

from kitroll.errors import KitrollError
from kitroll.progress import Progress

_log = logging.getLogger(__name__)


class Asker:
    """Ask before anything is changed: without an answer, the error says that nothing was.

    option is the one that answers the question, such as --yes. The question is logged, so it never has a value. The
    default and the answer aren't."""

    def __init__(self, terminal: TextIO | None, show: Callable[[str], object], progress: Progress) -> None:
        """The answers are read from the terminal. Without one, every question is an error. show prints a question."""
        self._terminal = terminal
        self._show = show
        self._progress = progress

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
            raise KitrollError(
                f'nothing was changed: "{question}" needs an answer. Give it at a terminal and without --quiet, '
                f"or with {option}"
            )
        return answer.strip()
