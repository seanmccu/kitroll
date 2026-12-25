"""The list to edit: its text, and what is left of it after the user changed it."""

from collections.abc import Sequence

from shelf import Shelf

from kitroll.compare import Comparison, Difference
from kitroll.editing import HEAD, WIDTH, SaveList
from kitroll.parts import Item


def listed(*parts: Sequence[Item]) -> SaveList:
    """The list for a Mac that has these items, and has saved none."""
    return SaveList([Comparison(Shelf({}), (), tuple(Difference(i.name, None, i) for i in part)) for part in parts])


def body(shown: SaveList) -> list[str]:
    """Its lines after those that say what to do."""
    assert shown.text.startswith(HEAD)
    return shown.text.removeprefix(HEAD).splitlines()


FILES = [Item("file .vimrc", "x"), Item("file .zprofile", "x")]
DOCK = [Item("setting dock size", 45, "45", "setting dock"), Item("setting dock color", "red", "red", "setting dock")]
VIEWER = [Item(f"setting viewer {name}", "x", "x", "setting viewer", whole=True) for name in ("theme", "font size")]


def test_it_has_a_line_for_each_item_and_one_for_a_group_that_is_only_taken_as_a_whole() -> None:
    shown = listed(FILES, [], [*DOCK, *VIEWER])
    assert body(shown) == [
        "",
        "# 2 things",
        "file .vimrc",
        "file .zprofile",
        "",  # a part without items has no heading
        "# 4 things",
        "setting dock size  # 45",
        "setting dock color  # red",
        "setting viewer  # 2 things",
        "#     theme, font size",  # what is in it says whether it is private, but not the values
    ]
    assert [entry.name for entry in shown.entries][-1] == "setting viewer"
    assert shown.entries[-1].items == ("setting viewer theme", "setting viewer font size")


def test_a_group_with_one_item_has_the_name_of_the_group() -> None:
    """So that deleting its line leaves out what the app has later on too."""
    (entry,) = listed(VIEWER[:1]).entries
    assert entry.name == "setting viewer" and entry.line == "setting viewer  # 1 thing"


def test_nothing_to_list_is_no_entries() -> None:
    assert listed([], []).entries == [] and listed().text == HEAD


def test_only_deleted_lines_are_left_out() -> None:
    shown = listed(FILES, DOCK, VIEWER)
    assert shown.left_out(shown.text) == [] and shown.unknown(shown.text) == []
    # In another order, indented, with Windows line ends stripped, and without what comes after the name
    text = "\n\n  setting viewer\nsetting dock size \n# file .vimrc\n\tfile .zprofile\t\n"
    assert [entry.name for entry in shown.left_out(text)] == ["file .vimrc", "setting dock color"]
    assert shown.unknown(text) == []


def test_a_line_that_is_none_of_the_lists_is_unknown() -> None:
    """Also one that was changed by accident: taking it for a deleted one would leave something out unasked."""
    shown = listed(DOCK, VIEWER)
    text = "setting dock size  # 46\n# fine\nsetting viewer theme\n\n+ setting viewer\n"
    assert shown.unknown(text) == [(1, "setting dock size  # 46"), (3, "setting viewer theme"), (5, "+ setting viewer")]


def test_a_value_with_a_line_end_or_a_hash_stays_on_its_line() -> None:
    odd = [Item("file a # b", "x", "one\ntwo \x1b[2J# three"), Item("file caf\udce9", "x")]
    shown = listed(odd)
    assert body(shown)[2:] == ["file a # b  # one\\ntwo \\x1b[2J# three", "file caf\\udce9"]
    assert shown.left_out(shown.text) == [] and shown.unknown(shown.text) == []
    assert shown.text.encode()  # it can be written to a file


def test_the_names_in_a_group_go_over_several_lines() -> None:
    names = [f"option {number}" for number in range(300)]
    shown = listed([Item(f"setting viewer {name}", "x", "", "setting viewer", whole=True) for name in names])
    comment = body(shown)[3:]
    assert all(line.startswith("#     ") and len(line) <= WIDTH for line in comment)
    assert " ".join(line.removeprefix("#     ") for line in comment) == ", ".join(names)
    assert all(len(line) <= WIDTH for line in HEAD.splitlines())


def test_no_value_is_in_the_repr_of_an_entry() -> None:
    assert "red" not in repr(listed(DOCK).entries)
