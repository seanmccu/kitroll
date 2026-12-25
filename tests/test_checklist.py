"""The checklist: which steps are on it, in which order, and which are one."""

from pathlib import Path

import pytest
from shelf import Shelf

from kitroll.checklist import Entry, entries
from kitroll.compare import Comparison, Difference, compare
from kitroll.errors import KitrollError
from kitroll.parts import NOT_KNOWN, Item, Place, Step, pane

PAGE = Place("this page", "https://example.com/download")
ACCESS, SHARING = pane("made-up.privacy?access"), pane("made-up.sharing", "then close it")


def left(*items: Item) -> Comparison:
    """A part that has these in the folder, and nothing on this Mac."""
    return Comparison(Shelf({}), items, tuple(Difference(item.name, None, item) for item in items))


def test_steps_that_open_the_same_place_are_one_and_stay_in_the_order_of_the_parts() -> None:
    apps = left(Item("app viewer", step=Step("download Viewer", f"from {PAGE.address}", PAGE)))
    access = left(
        Item("access viewer", True, "on", step=Step("allow Access", "for Viewer", ACCESS)),
        Item("access editor", True, "on", step=Step("allow Access", "for Editor", ACCESS)),
        Item("access other", True, "on", step=Step("allow Another", "for Editor", pane("made-up.privacy?another"))),
    )
    system = left(
        Item("system a", True, "on", step=Step("set A", "in Sharing", SHARING)),
        Item("system b", 5, "5", step=Step("run made-up-command", "with this value")),
        Item("system c", 7, "7", step=Step("set C", "in Sharing > More", SHARING)),
    )
    assert entries([apps, access, system], ["Clone your repos", "Enter the license"]) == [
        Entry("download Viewer", ((f"from {PAGE.address}", ""),), PAGE),
        Entry("allow Access", (("for Viewer", "on"), ("for Editor", "on")), ACCESS),
        Entry("allow Another", (("for Editor", "on"),), pane("made-up.privacy?another")),
        # Two things to do in one place: each value has what it is for, and what to do there at the end comes once
        Entry(
            "set A and set C",
            (("set A in Sharing", "on"), ("set C in Sharing > More", "7"), ("then close it", "")),
            SHARING,
        ),
        Entry("run made-up-command", (("with this value", "5"),)),
        Entry(own="Clone your repos"),
        Entry(own="Enter the license"),
    ]


def test_two_parts_can_have_the_same_step() -> None:
    """Such as all settings that only a newer kitroll knows. Their values are nobody's to set."""
    one, other = Item("setting a", "x", "x", step=NOT_KNOWN), Item("system b", "y", "y", step=NOT_KNOWN)
    assert entries([left(one), left(other)], []) == [Entry("update kitroll", ((NOT_KNOWN.about, ""),))]


def test_a_step_can_be_only_a_few_words() -> None:
    plain = Item("thing a", step=Step("wash it"))
    chosen = Item("thing b", "red", "red", step=Step("choose the color in System Settings"))
    assert entries([left(plain, chosen)], ["", "  \n", " made-up \n"]) == [
        Entry("wash it"),
        Entry("choose the color in System Settings", (("choose the color in System Settings", "red"),)),
        Entry(own="made-up"),
    ]


@pytest.mark.parametrize("problem", ["", "no answer"])
def test_only_what_this_mac_has_for_sure_is_left_out(problem: str, tmp_path: Path) -> None:
    names = ("thing done", "thing other", "thing unsure", "thing skipped", "thing kitroll does")
    shelf = Shelf(dict.fromkeys(names, "x"), steps={name: f"do {name}" for name in names[:-1]})
    shelf.store(tmp_path, shelf.read())
    shelf.mac = {"thing done": "x", "thing other": "y", "thing only here": "x"}
    shelf.unsure = {"thing unsure": "nobody knows"}
    shelf.unreadable = KitrollError(problem) if problem else None
    # Whatever the waiting list says
    for waiting in ({}, None, {"thing other": "why"}):
        todos = [entry.todo for entry in entries(compare([shelf], tmp_path, ["thing skipped"], waiting), [])]
        assert todos == (["do thing done"] if problem else []) + ["do thing other", "do thing unsure"]
