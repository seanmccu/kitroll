"""The numbered list of what differs, for the user to pick from. It goes by part and by app: each item has a number, and
so has a group of several, such as the settings of one app, for all of them at once.

What happens with what was picked is up to the command: kitroll join leaves it out, and kitroll compare takes it."""

import itertools
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from kitroll.asking import Asker
from kitroll.compare import Comparison, Difference, counted
from kitroll.report import Report


@dataclass(frozen=True)
class Choice:
    """A line of the list. Its number is its place in the list, from 1."""

    text: str  # logged, so it never has a value
    value: str = field(repr=False)
    names: tuple[str, ...]  # the items that go with it


class Choices:
    def __init__(self, found: Sequence[Comparison], line: Callable[[Difference], tuple[str, str]]) -> None:
        """line is what to show of an item: a text that can be logged, and the value apart."""
        self._parts = [
            (counted(len(each.differences), each.part.noun), _choices(each.differences, line))
            for each in found
            if each.differences
        ]
        self._all = [choice for _, choices in self._parts for choice in choices]

    def show(self, report: Report) -> None:
        """List them, with a heading for each part."""
        width, numbers = len(str(len(self._all))), itertools.count(1)
        for heading, choices in self._parts:
            report.heading(heading)
            for choice in choices:
                report.item(f"{next(numbers):>{width}}  {choice.text}", choice.value)

    def ask(self, asker: Asker, question: str, option: str) -> set[str]:
        """The names of the items that the user picks. It asks nothing if there are none."""
        numbers = asker.numbers(question, len(self._all), option) if self._all else set()
        return {name for number in numbers for name in self._all[number - 1].names}


def _choices(differences: Sequence[Difference], line: Callable[[Difference], tuple[str, str]]) -> list[Choice]:
    groups: dict[str, list[Difference]] = {}
    for difference in differences:
        item = difference.here or difference.saved
        groups.setdefault((item and item.group) or difference.name, []).append(difference)
    choices = []
    for group, members in groups.items():
        several = len(members) > 1
        if several:
            choices.append(Choice(f"{group}: all {len(members)}", "", tuple(member.name for member in members)))
        for member in members:
            text, value = line(member)
            choices.append(Choice(f"  {text}" if several else text, value, (member.name,)))
    return choices
