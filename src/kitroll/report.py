"""What a command found or did, item by item: the lines that cli.py prints on standard output."""

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum


class Level(StrEnum):
    """What a line says, with how it starts on the screen."""

    HEADING = "==> "
    ITEM = "    "
    OK = "    ok "
    WARN = "    !! "  # worth knowing. The command can still pass
    FAIL = "    FAIL "  # the command exits with 1


@dataclass(frozen=True)
class Line:
    level: Level
    text: str  # logged, so it never has a value
    value: str = ""  # shown after the text, and not logged

    @property
    def shown(self) -> str:
        return self._with(self.value)

    @property
    def logged(self) -> str:
        return self._with("***" if self.value else "")

    def _with(self, value: str) -> str:
        return f"{self.level}{self.text}" + (f": {value}" if value else "")


class Report:
    """Hands each line to on_line as it is added, so that a long command shows how far it is."""

    def __init__(self, on_line: Callable[[Line], None]) -> None:
        self._on_line = on_line
        self.failed = False  # whether any line was a FAIL

    def heading(self, text: str, value: str = "") -> None:
        self._on_line(Line(Level.HEADING, text, value))

    def item(self, text: str, value: str = "") -> None:
        self._on_line(Line(Level.ITEM, text, value))

    def ok(self, text: str, value: str = "") -> None:
        self._on_line(Line(Level.OK, text, value))

    def warn(self, text: str, value: str = "") -> None:
        self._on_line(Line(Level.WARN, text, value))

    def fail(self, text: str, value: str = "") -> None:
        self.failed = True
        self._on_line(Line(Level.FAIL, text, value))
