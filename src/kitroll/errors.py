"""The errors kitroll raises on purpose. Each says what went wrong, and what to do about it if that isn't clear."""

from collections.abc import Sequence


class KitrollError(Exception):
    """Base class. The message goes on the screen and in the log; what is added in unlogged is only shown, such as
    what a program printed."""

    def __init__(self, message: str, *, unlogged: str = "") -> None:
        super().__init__(message)
        self.unlogged = unlogged


class SettingsError(KitrollError):
    """The settings can't be used. Holds every problem found, so that they can all be fixed at once."""

    def __init__(self, problems: Sequence[str]) -> None:
        super().__init__("\n".join(problems))
        self.problems = tuple(problems)
