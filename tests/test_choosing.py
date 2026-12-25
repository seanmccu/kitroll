"""The numbered list to pick from: what gets a number, and what goes with it."""

from collections.abc import Sequence

import pytest
from shelf import Shelf
from terminal import Terminal

from kitroll.asking import Asker
from kitroll.choosing import Choices
from kitroll.compare import Comparison, Difference
from kitroll.parts import Item
from kitroll.progress import Progress
from kitroll.report import Line, Report


def choices(*parts: Sequence[Item]) -> Choices:
    """The list of what another Mac has, for a Mac with nothing."""
    found = [Comparison(Shelf({}), (), tuple(Difference(item.name, item, None) for item in part)) for part in parts]
    return Choices(found, lambda change: (change.name, change.here.shown if change.here else ""))


def lines(listed: Choices) -> list[Line]:
    shown: list[Line] = []
    listed.show(Report(shown.append))
    return shown


def pick(listed: Choices, typed: str) -> set[str]:
    asker = Asker(Terminal(f"{typed}\n"), Terminal().write, Progress(None))
    return listed.ask(asker, "Which of these?", "--no-confirm")


FILES = [Item("file .vimrc", "x"), Item("file .zprofile", "x")]
SETTINGS = [
    Item("setting dock color", "red", "red", "setting dock"),
    Item("setting dock size", 45, "45", "setting dock"),
    Item("setting finder path", True, "on", "setting finder"),
]


def test_it_goes_by_part_and_by_app_with_a_number_for_each_item_and_each_app() -> None:
    shown = lines(choices(FILES, [], SETTINGS))
    assert [line.shown for line in shown] == [
        "==> 2 things",
        "    1  file .vimrc",
        "    2  file .zprofile",
        "==> 3 things",  # a part without a difference has no heading
        "    3  setting dock: all 2",
        "    4    setting dock color: red",
        "    5    setting dock size: 45",
        "    6  setting finder path: on",  # alone in its group, which needs no number
    ]
    assert [line.logged for line in shown[5:]] == [
        "    4    setting dock color: ***",
        "    5    setting dock size: ***",
        "    6  setting finder path: ***",
    ]


def test_a_group_that_is_only_taken_as_a_whole_is_one_line() -> None:
    names = [f"setting viewer {number}" for number in range(300)]
    viewer = [Item(name, "x", "x", "setting viewer", whole=True) for name in names]
    painter = Item("setting painter theme", "dark", "dark", "setting painter", whole=True)
    listed = choices(FILES, [painter, *viewer], SETTINGS)
    assert [line.shown for line in lines(listed)[3:8]] == [
        "==> 301 things",
        "    3  setting painter theme: dark",  # alone in its group, it is a line of its own as anywhere
        "    4  setting viewer: 300 things",
        "==> 3 things",
        "    5  setting dock: all 2",
    ]
    assert pick(listed, "4") == set(names) and pick(listed, "3") == {painter.name}
    assert pick(listed, "6") == {"setting dock color"}


def test_the_heading_counts_all_that_is_listed_also_what_waits() -> None:
    """Such as an App Store app, on a Mac that can't tell whether it has it."""
    found = Comparison(Shelf({}), (), (Difference("file .vimrc", None, FILES[0], waiting=True),))
    assert lines(Choices([found], lambda change: (change.name, "")))[0].text == "1 thing"


@pytest.mark.parametrize(
    ("typed", "names"),
    [
        ("", set()),
        ("1", {"file .vimrc"}),
        ("3", {"setting dock color", "setting dock size"}),
        ("5", {"setting dock size"}),
        ("3 5", {"setting dock color", "setting dock size"}),
        ("2-3 6", {"file .zprofile", "setting dock color", "setting dock size", "setting finder path"}),
    ],
)
def test_a_number_picks_an_item_or_all_of_an_app(typed: str, names: set[str]) -> None:
    assert pick(choices(FILES, SETTINGS), typed) == names


def test_the_items_of_an_app_are_together_also_if_another_name_comes_between_them() -> None:
    between = Item("setting dock extra one", 1, "1", "setting dock extra")
    first, last = (Item(f"setting dock {name}", 1, "1", "setting dock") for name in ("color", "size"))
    listed = choices([first, between, last])
    assert [line.text.strip() for line in lines(listed)[1:]] == [
        "1  setting dock: all 2",
        "2    setting dock color",
        "3    setting dock size",
        "4  setting dock extra one",
    ]
    assert pick(listed, "3-4") == {"setting dock size", "setting dock extra one"}


def test_the_numbers_of_a_long_list_are_aligned() -> None:
    shown = lines(choices([Item(f"file {number}", "x") for number in range(10, 20)]))
    assert (shown[1].text, shown[10].text) == (" 1  file 10", "10  file 19")


def test_an_empty_list_asks_nothing() -> None:
    nobody = Asker(None, Terminal().write, Progress(None))
    assert lines(choices([])) == [] and choices([]).ask(nobody, "Which of these?", "--no-confirm") == set()
