"""The list of what kitroll add-mac is going to save, for the user to edit: a text with a line for each item, by the
name that skip in kitroll.toml takes. Deleting a line leaves that out."""

import os
import textwrap
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field

from kitroll import files
from kitroll.compare import Comparison, counted
from kitroll.errors import KitrollError
from kitroll.runner import Hidden, TerminalRunner

HEAD = """\
# This is what kitroll found on this Mac and is going to save. Delete the
# lines of what it shouldn't save, then save this file and close it. kitroll
# asks once more after that, and saves nothing before you say yes.
#
# What you delete goes under skip in this Mac's kitroll.toml, so later saves
# leave it out too. The line of an app stands for all of its settings.
#
# Lines that start with # don't count. If you delete all others, nothing is
# saved, and this Mac isn't added to the settings repo.
"""
WIDTH = 78  # of the lines that kitroll wraps: an editor can be in a terminal of 80
NOT_STARTED = (126, 127)  # the exit codes of a shell that couldn't run the command


@dataclass(frozen=True)
class Entry:
    """A line of the list that counts."""

    name: str  # as skip takes it: an item's own, or that of its group
    items: tuple[str, ...]  # the names of the items that go with it
    line: str = field(repr=False)  # as the list has it, with the value, so it is never logged
    more: str = ""  # lines under it that don't count


class SaveList:
    def __init__(self, found: Sequence[Comparison]) -> None:
        self._parts = [
            (counted(len(each.differences), each.part.noun), list(_entries(each))) for each in found if each.differences
        ]
        self.entries = [entry for _, entries in self._parts for entry in entries]

    @property
    def text(self) -> str:
        """What to give the user."""
        parts = (
            f"\n# {heading}\n" + "".join(f"{entry.line}\n{entry.more}" for entry in entries)
            for heading, entries in self._parts
        )
        return HEAD + "".join(parts)

    def left_out(self, text: str) -> list[Entry]:
        """The entries whose line isn't in the text any more."""
        lines = {line for _, line in _lines(text)}
        return [entry for entry in self.entries if lines.isdisjoint(_ways(entry))]

    def unknown(self, text: str) -> list[tuple[int, str]]:
        """The lines that are none of the list's, each with its number."""
        known = {way for entry in self.entries for way in _ways(entry)}
        return [(number, line) for number, line in _lines(text) if line not in known]


def edit(runner: TerminalRunner, text: str) -> str:
    """The text as the user leaves it in their editor, which is the one that git opens."""
    with files.throwaway("to-save.txt") as path:
        path.write_text(text, encoding="utf-8")
        # Not from a folder that can be in a repo: that could name another editor
        said = runner.run(["git", "var", "GIT_EDITOR"], cwd=path.parent).stdout
        editor = os.fsdecode(said).rstrip("\n")
        # As git starts it: it can have options, such as code --wait
        code = runner.hand_over(["/bin/sh", "-c", Hidden(f'{editor} "$@"'), "sh", str(path)])
        # No other code counts. Apple's vi ends with 1 after any typo, although it saved the file
        if code in NOT_STARTED:
            raise KitrollError(
                f"your editor couldn't be started (exit {code}). It is the one that git opens: git var GIT_EDITOR "
                "shows it, and git config --global core.editor sets it"
            )
        return path.read_text(encoding="utf-8", errors="replace")


def _entries(found: Comparison) -> Iterator[Entry]:
    """The lines of a part. A group that is only taken as a whole, such as an app's settings, has one, also if there is
    only one item in it now. The names of its items come under that, since they say whether it is private."""
    whole: dict[str, list[str]] = {}
    for item in (difference.item for difference in found.differences):
        if item.whole:
            whole.setdefault(item.group, []).append(item.name)
        else:
            yield Entry(item.name, (item.name,), _line(item.name, item.shown))
    for group, names in whole.items():
        inside = ", ".join(name.removeprefix(f"{group} ") for name in names)
        yield Entry(group, tuple(names), _line(group, counted(len(names), found.part.noun)), _comment(inside))


def _line(name: str, about: str) -> str:
    return _printable(f"{name}  # {about}" if about else name).strip()


def _ways(entry: Entry) -> tuple[str, str]:
    """The ways to write an entry's line: as kitroll wrote it, or without what comes after the name."""
    return entry.line, _line(entry.name, "")


def _lines(text: str) -> Iterator[tuple[int, str]]:
    """The lines that count, each with its number."""
    for number, line in enumerate(text.split("\n"), 1):
        if line.strip() and not line.lstrip().startswith("#"):
            yield number, line.strip()


def _comment(text: str) -> str:
    """Lines that don't count. Not one long line: vi shows only the start of one that doesn't fit on the screen."""
    margin = "#     "
    lines = textwrap.wrap(_printable(text), WIDTH, initial_indent=margin, subsequent_indent=margin)
    return "".join(f"{line}\n" for line in lines)


def _printable(text: str) -> str:
    """On one line, with a character that can't be seen written out."""
    return "".join(c if c.isprintable() else c.encode("unicode_escape").decode() for c in text)
