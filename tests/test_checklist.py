"""The checklist: which steps are on it, in which order, and which are one."""

from pathlib import Path

import pytest
from shelf import Shelf

from kitroll.checklist import RESTORE, Entry, entries, needs_access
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
    # Whatever the waiting list says of them
    for waiting in ({}, None, {"thing other": "why"}):
        todos = [entry.todo for entry in entries(compare([shelf], tmp_path, ["thing skipped"], waiting), [])]
        steps = (["do thing done"] if problem else []) + ["do thing other", "do thing unsure"]
        # Without a list, what kitroll does waits for the first restore
        assert todos == steps + ([RESTORE] if waiting is None else [])


# What waits for a restore


def waits(shelf: Shelf, *names: str, unsure: tuple[str, ...] = (), problem: str = "") -> Comparison:
    """A part that has these in the folder. All wait but for what it can only not tell about."""
    items = tuple(Item(name, "x", step=Step(shelf.steps[name]) if name in shelf.steps else None) for name in names)
    differences = () if problem else tuple(Difference(item.name, None, item, waiting=True) for item in items)
    why = {name: f"why {name}" for name in names}
    return Comparison(shelf, items, differences, why, unsure, KitrollError(problem) if problem else None)


def test_the_next_restore_comes_after_what_it_needs_and_before_the_parts_that_have_nothing_for_it() -> None:
    files, apps, exports, system = (Shelf({}, noun) for noun in ("file", "app", "export", "system setting"))
    apps.steps, system.steps = {"app b": "download B"}, {"system a": "set A"}
    apps.by_hand = {"app c": Step("sign in", "to get C", PAGE, then_restore=True)}
    exports.by_hand = {"export a": Step("import A", "by hand")}
    found = [
        waits(files, "file a", "file b"),
        waits(apps, "app a", "app b", "app c"),
        waits(exports, "export a"),
        waits(system, "system a"),
    ]
    assert entries(found, ["Clone your repos"]) == [
        Entry("sign in", (("to get C", ""),), PAGE),  # before the downloads, although its name comes later
        Entry("download B"),
        Entry("import A", (("by hand", ""),)),
        # Not the export, for which another restore does nothing
        Entry(RESTORE, (("to get what waits for it: 2 files, 2 apps", ""),)),
        Entry("set A"),
        Entry(own="Clone your repos"),
    ]
    # The part gets the reasons too, but never what has a step already
    assert apps.told == [("app a", "why app a"), ("app c", "why app c")] and system.told == []


def test_without_anything_for_it_the_next_restore_is_no_step() -> None:
    exports = Shelf({})
    exports.by_hand = {"thing a": Step("import A")}
    assert entries([waits(exports, "thing a")], []) == [Entry("import A")]
    # This Mac had it. A restore would put back what is older
    assert entries([waits(Shelf({}), "thing a", unsure=("thing a",))], []) == []


def test_a_part_that_cant_be_read_is_not_asked_and_its_items_wait_for_a_restore() -> None:
    shelf = Shelf({})
    shelf.by_hand, shelf.cant_read = {"thing a": Step("never said")}, ["thing a"]
    found = [waits(shelf, "thing a", problem="no answer")]
    assert entries(found, []) == [Entry(RESTORE, (("to get what waits for it: 1 thing", ""),))]
    assert needs_access(found) == [] and shelf.told == []


def test_full_disk_access_is_one_step_with_the_first_part_that_needs_it_for_what_waits() -> None:
    plain, one, other, last = (Shelf({}, noun) for noun in ("file", "setting", "app setting", "system setting"))
    one.cant_read, one.cant_change = ["thing here"], ["thing b"]  # one of them is only here, and nothing waits for it
    one.by_hand = {"thing b": Step("close B", then_restore=True)}
    other.cant_read = ["thing group"]
    last.cant_read, last.steps = ["thing step"], {"thing step": "do it"}
    grouped = Item("thing group c", "x", group="thing group")
    found = [
        waits(plain, "thing a"),
        waits(one, "thing b"),
        Comparison(other, (grouped,), (Difference(grouped.name, None, grouped, waiting=True),), {grouped.name: "why"}),
        waits(last, "thing step"),
    ]
    assert needs_access(found) == ["thing b", "thing group"]
    access = [Step("allow Access", about, ACCESS) for about in ("for these", "if you want to")]
    assert entries(found, [], access) == [
        Entry("allow Access", (("for these", ""), ("if you want to", "")), ACCESS),
        Entry("close B"),
        Entry(RESTORE, (("to get what waits for it: 1 file, 1 setting, 1 app setting", ""),)),
        Entry("do it"),
    ]
