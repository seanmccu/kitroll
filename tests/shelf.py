"""A made-up part of a Mac's setup, for the tests of the core and the commands."""

import json
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path

from kitroll.errors import KitrollError
from kitroll.parts import Commands, Item, Part, Result, Step


class Shelf:
    """A part that keeps things on a shelf. mac is what this Mac has, by name. Like Homebrew, it does everything it is
    asked for in one go."""

    def __init__(self, mac: Mapping[str, str], noun: str = "thing", steps: Mapping[str, str] | None = None) -> None:
        self.noun = noun
        self.mac = dict(mac)
        self.steps = steps or {}
        self.unreadable: Exception | None = None
        self.failing: dict[str, str] = {}  # what can't be put on the shelf, and why
        self.stops_at = ""  # where a restore is cut off
        self.stops_with: BaseException | None = None  # by what. Without it, the rest is just never mentioned
        self.asked: list[list[str]] = []
        self.unsaved: dict[str, str] = {}
        self.unsure: dict[str, str] = {}  # what this Mac can't tell whether it has, and why
        self.cant_read: list[str] = []  # what needs Full Disk Access to be read, by the names of items or groups
        self.cant_change: list[str] = []  # and to be set
        self.first: dict[str, str] = {}  # what needs an edit of kitroll.toml first, and which
        self.whole = False  # whether its groups are only taken as a whole
        self.wanted: list[str] = []  # the items that it was asked what to close for, before the last restore
        self.by_hand: dict[str, Step] = {}  # what a person has to do for an item that waits
        self.told: list[tuple[str, str]] = []  # what waits, and why, as it was told for the last checklist
        self.runs: Mapping[str, Commands] = {}  # what it runs from kitroll.toml, by the name of the item it is for

    def _item(self, name: str, value: str) -> Item:
        words = name.split()
        group = " ".join(words[:2]) if len(words) > 2 else ""
        step = Step(self.steps[name]) if name in self.steps else None
        return Item(name, value, value, group, step, self.whole)

    def commands(self) -> Mapping[str, Commands]:
        return self.runs

    def read(self) -> list[Item]:
        if self.unreadable:
            raise self.unreadable
        return [self._item(name, value) for name, value in self.mac.items()]

    def to_close(self, items: Sequence[Item]) -> list[str]:
        self.wanted = [item.name for item in items]
        return [f"{item.name}: its box is open" for item in items if "vase" in item.name]

    def restore(self, items: Sequence[Item]) -> Iterator[Result]:
        self.asked.append([item.name for item in items])
        for item in items:
            if item.name == self.stops_at:
                if self.stops_with:
                    raise self.stops_with
                return
            if item.name in self.failing:
                yield Result(item.name, KitrollError(self.failing[item.name]))
            else:
                self.mac[item.name] = str(item.value)
                yield Result(item.name)

    def replaced(self, items: Sequence[Item]) -> list[Item]:
        here = [(item, self.mac.get(item.name)) for item in items]
        return [Item(item.name, value) for item, value in here if value is not None]

    def to_do(self, waits: Sequence[tuple[Item, str]]) -> dict[str, Step]:
        self.told = [(item.name, why) for item, why in waits]
        return {name: self.by_hand[name] for name, _ in self.told if name in self.by_hand}

    def load(self, folder: Path) -> list[Item]:
        file = folder / f"{self.noun}.json"
        return [self._item(*pair) for pair in json.loads(file.read_text()).items()] if file.exists() else []

    def store(self, folder: Path, items: Sequence[Item]) -> None:
        folder.mkdir(exist_ok=True)
        (folder / f"{self.noun}.json").write_text(json.dumps({item.name: item.value for item in items}))

    def gaps(self) -> dict[str, str]:
        return self.unsaved

    def protected(self, items: Sequence[Item]) -> list[str]:
        return [*self.cant_read, *(item.name for item in items if item.name in self.cant_change)]

    def why_unsure(self, item: Item) -> str | None:
        return self.unsure.get(item.name)

    def needs_first(self, item: Item) -> str | None:
        return self.first.get(item.name)


def keep_nothing(part: Part, items: Sequence[Item]) -> None:
    """For a restore in a test that isn't about the backup."""
