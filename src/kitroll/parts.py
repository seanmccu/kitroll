"""What a part of a Mac's setup is to the core: its items, and what it does with them. Apps, settings and config files
are parts. A part knows its own items and nothing of the others, and the core (compare.py) knows no part by name."""

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from kitroll.errors import KitrollError

# What an item has kitroll run of what somebody wrote in kitroll.toml: what each command is for, such as save, and the
# command
Commands = Sequence[tuple[str, str]]


@dataclass(frozen=True)
class Place:
    """What macOS can open for a step, such as a web page or a pane of System Settings."""

    name: str  # what the question calls it, such as "this page"
    # As macOS's open takes it. It is logged. One that isn't from kitroll itself could name a file or an app, and open
    # starts those. So the part that has it checks it first
    address: str
    then: str = ""  # what to do there before the next step, such as to close a window that is in the way of it
    app: bool = False  # whether the address is the identifier of an app on this Mac, to open that


def pane(address: str, then: str = "") -> Place:
    """A pane of System Settings, by the identifier that macOS has for it, and perhaps a ? and a place in the pane."""
    return Place("System Settings", f"x-apple.systempreferences:{address}", then)


@dataclass(frozen=True)
class Step:
    """What a person has to do for an item. It is logged, and it is in the output of status --json, so it never has the
    item's value in it: the screen shows that after it.

    The checklist has one step for all items that open the same place, or else that have the same todo. So items that
    belong together, such as the apps that need the same permission, have the same todo and differ in about."""

    todo: str  # such as "download Viewer"
    about: str = ""  # the rest of the sentence, such as "from https://example.com/download"
    opens: Place | None = None  # where to do it. None if there is nothing to open, such as for a command to run
    then_restore: bool = False  # whether a restore can get the item after it. Without that, the person does all of it

    @property
    def text(self) -> str:
        """All of it on one line."""
        return f"{self.todo} {self.about}".rstrip()


# The step for a setting in the folder that a part doesn't know. The folder can come from a Mac with a newer kitroll, or
# from before the setting was taken out
NOT_KNOWN = Step("update kitroll", "since this version doesn't know the setting")


@dataclass(frozen=True)
class Need:
    """What a restore needs from a person before it can get an item, if kitroll can't tell whether it is so. A restore
    asks, and without a yes the item waits. It is logged, so it never has a value in it."""

    question: str
    why: str  # why the item waits without a yes, with what to do. It is also said of several items at once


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
    step: Step | None = None  # what a person has to do to get this on a Mac, for what kitroll can't do
    # Whether a list to choose from has only one line for the group, and none for each item in it. For a group that can
    # have hundreds, which nobody goes through one by one. It is the same for all items of a group
    whole: bool = False
    # Whether a save takes it out of the folder, also if it waits for a restore, and another Mac can't get it from
    # there. For what may never be in the settings repo, such as an address with a password in it
    to_remove: bool = False
    need: Need | None = None  # what a restore asks before it gets this. All items with the same one share the question

    @property
    def to_set(self) -> str:
        """The value that a person has to set, to show after the step. Empty for an item that has none to set, such as
        an app to download or a setting that this kitroll doesn't know."""
        return self.shown if self.step not in (None, NOT_KNOWN) and self.value is not None else ""


@dataclass(frozen=True)
class Result:
    """What came of one item in a restore. Without a problem, this Mac has it now."""

    name: str
    problem: KitrollError | None = None
    sign_out: bool = False  # whether it takes effect only once the user has signed out and in again


def on_screen(value: object) -> str:
    """A setting's value as the screen has it."""
    return ("on" if value else "off") if isinstance(value, bool) else str(value)


def printable(text: str) -> str:
    """On one line, with a character that can't be seen written out."""
    return "".join(c if c.isprintable() else c.encode("unicode_escape").decode() for c in text)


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
        """The apps that run now, and have to be closed before a restore can get these items: a line for each, for the
        user to see before the question. It is logged, so it never has a value in it. A restore looks again, and what
        needs an app that still runs then has that as its problem."""
        ...

    def restore(self, items: Sequence[Item]) -> Iterator[Result]:
        """Get these items on this Mac, and say what came of each as soon as it's known. They come from load, all in one
        call, since some programs do them all at once. One that fails doesn't stop the others. Items with a step aren't
        among them."""
        ...

    def replaced(self, items: Sequence[Item]) -> Sequence[Item]:
        """What this Mac has now that a restore of these items would replace, by the same names: read again, and as it
        is. So it can be private, or what read doesn't understand. It is only for a backup on this Mac, which store
        writes. It never gets in a Difference, where a save would take it, and it has no value to show. If something is
        there and can't be read, a restore must not replace it: raise a KitrollError, or have that fail for it."""
        ...

    def to_do(self, waits: Sequence[tuple[Item, str]]) -> Mapping[str, Step]:
        """What a person has to do for items that a restore couldn't get, by the names of those, such as closing an app.
        They are items without a step of their own that wait, each with why, as the waiting list has it. One that only
        needs another restore has no step here. Called only after a read that worked."""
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
        """What needs Full Disk Access: what the last read couldn't read without it, and what of these items a restore
        couldn't set. By the names of items or groups."""
        ...

    def why_unsure(self, item: Item) -> str | None:
        """Why the part can't tell whether this Mac has an item, for one that its folder has and read didn't find: such
        as that the program that lists it is missing. None if it isn't here."""
        ...

    def needs_first(self, item: Item) -> str | None:
        """What the user has to change in this Mac's kitroll.toml before the part can take an item from a Mac's folder,
        such as: add ".zprofile" to files. None if there is nothing. An item in this Mac's own folder that needs it
        never waits, so the next save takes it out. kitroll never writes kitroll.toml. This is logged, so it never has a
        value in it."""
        ...
