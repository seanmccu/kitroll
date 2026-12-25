"""What a part of a Mac's setup is to the core: its items, and what it does with them. Apps, settings and config files
are parts. A part knows its own items and nothing of the others, and the core (compare.py) knows no part by name."""

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from kitroll.errors import KitrollError

# The step for a setting in the folder that a part doesn't know. The folder can come from a Mac with a newer kitroll, or
# from before the setting was taken out
NOT_KNOWN = "update kitroll, since this version doesn't know the setting"

# What an item has kitroll run of what somebody wrote in kitroll.toml: what each command is for, such as save, and the
# command
Commands = Sequence[tuple[str, str]]


@dataclass(frozen=True)
class Item:
    """One thing that a Mac has, or that its folder in the settings repo has."""

    # As status shows it and skip takes it, such as "cask docker-desktop". Its first word says what it is. It is logged,
    # so it never has a value in it
    name: str
    # Two items are the same if this is equal. What it is, is up to the part. In no repr, so that it can't get in a log
    value: object = field(default=None, repr=False)
    shown: str = field(default="", repr=False)  # the value on the screen, for one that fits on a line
    group: str = ""  # the name of several items together, such as all settings of an app. skip takes it too
    # What a person has to do to get this on a Mac, for what kitroll can't do. It is logged, and it is in the output of
    # status --json, so it never has the value in it: the screen shows that after it
    step: str = ""
    # Whether a list to choose from has only one line for the group, and none for each item in it. For a group that can
    # have hundreds, which nobody goes through one by one. It is the same for all items of a group
    whole: bool = False


@dataclass(frozen=True)
class Result:
    """What came of one item in an apply. Without a problem, this Mac has it now."""

    name: str
    problem: KitrollError | None = None
    sign_out: bool = False  # whether it takes effect only once the user has signed out and in again


def on_screen(value: object) -> str:
    """A setting's value as the screen has it."""
    return ("on" if value else "off") if isinstance(value, bool) else str(value)


class Part(Protocol):
    @property
    def noun(self) -> str:
        """What one item is called where they are counted, such as "app". More of them get an s."""
        ...

    def commands(self) -> Mapping[str, Commands]:
        """The commands from kitroll.toml that this part runs, by the name of the item they are for. The user is shown
        them before they run on this Mac for the first time, and the part runs none that wasn't approved
        (approved.py)."""
        ...

    def read(self) -> Sequence[Item]:
        """This Mac's items. If they can't be read, raise a KitrollError: an item that is left out looks like one that
        is gone, and a save takes it out of the folder."""
        ...

    def to_close(self, items: Sequence[Item]) -> Sequence[str]:
        """The apps that run now, and have to be closed before an apply can get these items: a line for each, for the
        user to see before the question. It is logged, so it never has a value in it. An apply looks again, and what
        needs an app that still runs then has that as its problem."""
        ...

    def apply(self, items: Sequence[Item]) -> Iterator[Result]:
        """Get these items on this Mac, and say what came of each as soon as it's known. They come from load, all in one
        call, since some programs do them all at once. One that fails doesn't stop the others. Items with a step aren't
        among them."""
        ...

    def load(self, folder: Path) -> Sequence[Item]:
        """The items in a Mac's folder. None if the folder has nothing of this part."""
        ...

    def store(self, folder: Path, items: Sequence[Item]) -> None:
        """Make these the only items of this part in a Mac's folder. They come from read and load. What other parts
        have in the same file stays."""
        ...

    def gaps(self) -> Mapping[str, str]:
        """What the part sees on this Mac and doesn't save, by name, with what to do about each."""
        ...

    def protected(self, items: Sequence[Item]) -> Sequence[str]:
        """What needs Full Disk Access: what the last read couldn't read without it, and what of these items an apply
        couldn't set. By the names of items or groups."""
        ...

    def why_unsure(self, item: Item) -> str | None:
        """Why the part can't tell whether this Mac has an item, for one that its folder has and read didn't find: such
        as that the program that lists it is missing. None if it isn't here."""
        ...

    def needs_first(self, item: Item) -> str | None:
        """What the user has to change in this Mac's kitroll.toml before the part can take an item from another Mac's
        folder, such as: add ".zprofile" to files. None if there is nothing. kitroll never writes that file. It is
        logged, so it never has a value in it."""
        ...
