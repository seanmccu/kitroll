"""The core, with a made-up part: which side wins, what waits, and what goes on when something fails."""

from collections.abc import Sequence
from pathlib import Path

import pytest
from shelf import Shelf, keep_nothing

from kitroll import waiting
from kitroll.compare import (
    INTERRUPTED,
    Comparison,
    compare,
    compare_folders,
    gaps,
    never_got,
    only,
    protected,
    restore,
    still_waiting,
    store,
    summary,
)
from kitroll.errors import KitrollError
from kitroll.parts import Item, Part, Result

SECRET = "made-up-5ecret"


class Setup:
    """One Mac with its folder and its waiting list."""

    def __init__(self, tmp_path: Path, *parts: Shelf) -> None:
        self.parts: Sequence[Part] = parts
        self.folder, self.list = tmp_path / "desktop", tmp_path / "waiting.json"
        self.skip: list[str] = []

    def compare(self) -> list[Comparison]:
        return compare(self.parts, self.folder, self.skip, waiting.read(self.list))

    def save(self) -> str:
        found = self.compare()
        store(found, self.folder)
        waiting.write(self.list, never_got(found))
        return summary(found)

    def restore(self) -> dict[str, str | None]:
        """What came of each item, None for one that is done."""
        results: list[Result] = []
        restore(self.compare(), self.list, keep_nothing, results.append)
        assert len({result.name for result in results}) == len(results)
        return {result.name: None if result.problem is None else str(result.problem) for result in results}


def saved(setup: Setup, shelf: Shelf) -> dict[str, object]:
    return {item.name: item.value for item in shelf.load(setup.folder)}


# Each row of the table in docs/design.md: what the Mac has, what the folder has, whether it waits, and then what both
# have after a save, and after a restore
ROWS = {
    "only on this Mac": ("mac", None, False, ("mac", "mac"), ("mac", None)),
    "different": ("mac", "folder", False, ("mac", "mac"), ("folder", "folder")),
    "only in the folder": (None, "folder", False, (None, None), ("folder", "folder")),
    "waiting, and not on this Mac": (None, "folder", True, (None, "folder"), ("folder", "folder")),
    "waiting, and different": ("mac", "folder", True, ("mac", "folder"), ("folder", "folder")),
    "the same": ("both", "both", False, ("both", "both"), ("both", "both")),
    "waiting, and the same by now": ("both", "both", True, ("both", "both"), ("both", "both")),
}


@pytest.mark.parametrize(("here", "there", "waits", "after_save", "after_restore"), ROWS.values(), ids=ROWS)
@pytest.mark.parametrize("command", ["save", "restore"])
def test_which_side_wins(
    here: str | None,
    there: str | None,
    waits: bool,
    after_save: tuple[str | None, str | None],
    after_restore: tuple[str | None, str | None],
    command: str,
    tmp_path: Path,
) -> None:
    shelf = Shelf({"thing other": "x"} | ({"thing it": here} if here else {}))
    setup = Setup(tmp_path, shelf)
    shelf.store(setup.folder, [Item("thing other", "x"), *([Item("thing it", there)] if there else [])])
    waiting.write(setup.list, {"thing it": "why"} if waits else {})
    if command == "save":
        setup.save()
        still = {"thing it": "why"} if waits and here != there else {}
    else:
        setup.restore()
        still = {}
    expected = after_save if command == "save" else after_restore
    assert (shelf.mac.get("thing it"), saved(setup, shelf).get("thing it")) == expected
    assert waiting.read(setup.list) == still
    assert shelf.mac["thing other"] == saved(setup, shelf)["thing other"] == "x"
    # A second one finds nothing to do
    if command == "save":
        assert setup.save() == ""
    else:
        assert setup.restore() == {}


def test_without_a_waiting_list_everything_in_the_folder_waits(tmp_path: Path) -> None:
    """A new Mac with the folder of an old one: it has some settings of its own already."""
    shelf = Shelf({"thing a": "new Mac's", "thing c": "new Mac's"})
    setup = Setup(tmp_path, shelf)
    shelf.store(setup.folder, [Item("thing a", "old"), Item("thing b", "old")])
    assert setup.save() == "1 thing"
    assert saved(setup, shelf) == {"thing a": "old", "thing b": "old", "thing c": "new Mac's"}
    assert waiting.read(setup.list) == {"thing a": "", "thing b": ""}


def test_a_save_after_a_half_failed_restore_takes_nothing_out(tmp_path: Path) -> None:
    shelf = Shelf({})
    shelf.failing = {"thing b": "nobody was signed in"}
    setup = Setup(tmp_path, shelf)
    shelf.store(setup.folder, [Item(f"thing {name}", "x") for name in "abc"])
    assert setup.restore() == {"thing a": None, "thing b": "nobody was signed in", "thing c": None}
    assert shelf.asked == [["thing a", "thing b", "thing c"]]  # in one call
    assert waiting.read(setup.list) == {"thing b": "nobody was signed in"}
    assert setup.save() == ""
    assert saved(setup, shelf).keys() == {"thing a", "thing b", "thing c"}
    shelf.failing = {}
    assert setup.restore() == {"thing b": None}
    assert waiting.read(setup.list) == {}


@pytest.mark.parametrize("listed", [True, False])
def test_a_restore_of_only_some_leaves_the_others_and_what_waits_of_them(listed: bool, tmp_path: Path) -> None:
    shelf = Shelf({"thing changed": "mac"}, steps={"thing step": "do it", "thing other step": "do it"})
    shelf.failing = {"thing fails": "nobody was signed in"}
    setup = Setup(tmp_path, shelf)
    names = ("changed", "done", "fails", "step", "other step", "waits")
    shelf.store(setup.folder, [Item(f"thing {name}", "folder") for name in names])
    if listed:
        waiting.write(setup.list, {"thing waits": "why", "thing done": "why"})
    wanted = {"thing done", "thing fails", "thing step"}
    results: list[Result] = []
    left = restore(setup.compare(), setup.list, keep_nothing, results.append, wanted.__contains__)
    (after,), (again,) = left, setup.compare()  # it is what another look finds
    assert (after.differences, after.waiting) == (again.differences, again.waiting)
    assert [result.name for result in results] == ["thing done", "thing fails"] == shelf.asked[0]
    assert shelf.mac == {"thing changed": "mac", "thing done": "folder"}
    # Without a list everything waited, so what wasn't wanted still does
    others = {"thing waits": "why"} if listed else {f"thing {name}": "" for name in ("changed", "other step", "waits")}
    assert waiting.read(setup.list) == {"thing fails": "nobody was signed in", "thing step": "do it"} | others


@pytest.mark.parametrize("stop", [KeyboardInterrupt(), RuntimeError("a bug")])
def test_a_save_after_a_restore_that_was_stopped_takes_nothing_out(stop: BaseException, tmp_path: Path) -> None:
    first, second = Shelf({}), Shelf({}, "other")
    first.stops_at, first.stops_with = "thing b", stop
    setup = Setup(tmp_path, first, second)
    first.store(setup.folder, [Item("thing a", "x"), Item("thing b", "x")])
    second.store(setup.folder, [Item("other c", "x")])
    with pytest.raises(type(stop)):
        setup.restore()
    assert waiting.read(setup.list) == {"thing b": INTERRUPTED, "other c": INTERRUPTED}
    assert setup.save() == ""
    assert saved(setup, first).keys() == {"thing a", "thing b"} and saved(setup, second).keys() == {"other c"}


def test_the_waiting_list_is_written_before_anything_changes(tmp_path: Path) -> None:
    """As when the power goes in the middle, and nothing after it runs."""
    shelf = Shelf({})
    setup = Setup(tmp_path, shelf)
    shelf.store(setup.folder, [Item("thing a", "x"), Item("thing b", "x")])
    seen = []
    restore(setup.compare(), setup.list, keep_nothing, lambda _: seen.append(waiting.read(setup.list)))
    assert seen[0] == {"thing a": INTERRUPTED, "thing b": INTERRUPTED}


@pytest.mark.parametrize(
    ("stop", "why"),
    [
        (KitrollError("brew failed"), "brew failed"),
        (OSError("no space left"), "no space left"),
        (None, "kitroll can't tell whether this was done"),
    ],
)
def test_a_part_that_stops_early_fails_what_is_left_and_the_next_part_goes_on(
    stop: Exception | None, why: str, tmp_path: Path
) -> None:
    first, second = Shelf({}), Shelf({}, "other")
    first.stops_at, first.stops_with = "thing b", stop
    setup = Setup(tmp_path, first, second)
    first.store(setup.folder, [Item(f"thing {name}", "x") for name in "abc"])
    second.store(setup.folder, [Item("other d", "x")])
    assert setup.restore() == {"thing a": None, "thing b": why, "thing c": why, "other d": None}
    assert waiting.read(setup.list) == {"thing b": why, "thing c": why}


@pytest.mark.parametrize("error", [KitrollError("needs Full Disk Access"), PermissionError("needs Full Disk Access")])
@pytest.mark.parametrize("listed", [True, False])
def test_a_part_that_cant_be_read_is_left_alone(error: Exception, listed: bool, tmp_path: Path) -> None:
    broken, fine = Shelf({"thing a": "x"}), Shelf({"other c": "new"}, "other")
    setup = Setup(tmp_path, broken, fine)
    broken.store(setup.folder, [Item("thing a", "old"), Item("thing b", "old")])
    if listed:
        waiting.write(setup.list, {"thing b": "why"})
    broken.unreadable = error
    assert str(setup.compare()[0].problem) == "needs Full Disk Access"
    assert setup.save() == "1 other" and setup.restore() == {}
    assert saved(setup, broken) == {"thing a": "old", "thing b": "old"} and broken.mac == {"thing a": "x"}
    # What waited still does, so that the first save that can read it doesn't take it out
    assert waiting.read(setup.list) == ({"thing b": "why"} if listed else {"thing a": "", "thing b": ""})


@pytest.mark.parametrize("skip", ["thing app a", "thing app"])
@pytest.mark.parametrize("waits", [True, False])
def test_what_is_skipped_is_not_saved_or_restored_and_leaves_the_folder(skip: str, waits: bool, tmp_path: Path) -> None:
    """By its own name, or by that of its group."""
    shelf = Shelf({"thing app a": "mac", "thing application": "mac"})
    setup = Setup(tmp_path, shelf)
    setup.skip = [skip, ""]
    shelf.store(setup.folder, [Item("thing app a", "folder"), Item("thing application", "folder")])
    waiting.write(setup.list, {"thing app a": "why"} if waits else {})
    assert setup.restore() == {"thing application": None}
    assert shelf.mac == {"thing app a": "mac", "thing application": "folder"}
    assert setup.save() == "1 thing"
    assert saved(setup, shelf) == {"thing application": "folder"} and waiting.read(setup.list) == {}
    assert setup.save() == ""


def test_what_only_a_person_can_do_waits_until_it_is_done(tmp_path: Path) -> None:
    steps = {"thing b": "turn on Remote Login"}
    shelf = Shelf({}, steps=steps)
    setup = Setup(tmp_path, shelf)
    shelf.store(setup.folder, [Item("thing a", "x"), Item("thing b", "x")])
    assert setup.restore() == {"thing a": None} and shelf.asked == [["thing a"]]
    assert waiting.read(setup.list) == steps
    assert setup.save() == "" and saved(setup, shelf).keys() == {"thing a", "thing b"}
    shelf.mac["thing b"] = "x"
    assert setup.save() == "" and waiting.read(setup.list) == {}


def test_what_a_part_cant_tell_waits(tmp_path: Path) -> None:
    """Such as an App Store app on a Mac without the program that lists those."""
    shelf = Shelf({"thing a": "x"})
    setup = Setup(tmp_path, shelf)
    shelf.store(setup.folder, [Item(f"thing {name}", "x") for name in "abc"])
    waiting.write(setup.list, {})
    shelf.unsure = {"thing a": "no idea", "thing b": "no idea"}
    assert setup.save() == "1 thing"
    assert saved(setup, shelf).keys() == {"thing a", "thing b"}  # c is gone for sure
    assert still_waiting(setup.compare()) == {"thing b": "no idea"}
    # Only until the part can tell again: this Mac had it, so a save then takes what it has
    assert waiting.read(setup.list) == {}
    shelf.mac["thing b"], shelf.unsure = "newer", {}
    assert setup.save() == "1 thing" and saved(setup, shelf)["thing b"] == "newer"
    # One that is skipped goes, and one that waits already keeps its reason
    del shelf.mac["thing b"]
    shelf.unsure = {"thing b": "no idea"}
    waiting.write(setup.list, {"thing b": "why"})
    setup.save()
    assert waiting.read(setup.list) == {"thing b": "why"}
    setup.skip = ["thing b"]
    assert setup.save() == "1 thing" and saved(setup, shelf).keys() == {"thing a"}


def test_a_summary_counts_what_a_save_changes(tmp_path: Path) -> None:
    things, others = Shelf({"thing a": "new", "thing b": "x"}), Shelf({"other c": "x"}, "other")
    setup = Setup(tmp_path, things, others)
    things.store(setup.folder, [Item("thing a", "old"), Item("thing gone", "x")])
    waiting.write(setup.list, {})
    assert setup.save() == "3 things, 1 other"


def test_gaps_leave_out_what_is_skipped_or_differs(tmp_path: Path) -> None:
    things, others = Shelf({"thing a": "new"}), Shelf({}, "other")
    setup = Setup(tmp_path, things, others)
    things.unsaved = {"thing a": "do this", "thing b": "do this", "thing c": "do this"}
    others.unsaved = {"other d": "do that"}
    assert gaps(setup.compare(), ["thing b"]) == {"thing c": "do this", "other d": "do that"}


def test_what_needs_full_disk_access_is_what_cant_be_read_and_what_a_restore_couldnt_set(tmp_path: Path) -> None:
    things, others = Shelf({"thing box a": "mac", "thing box b": "mac", "thing c": "mac"}), Shelf({}, "other")
    setup = Setup(tmp_path, things, others)
    things.store(setup.folder, [Item(name, "folder") for name in things.mac])
    waiting.write(setup.list, {"thing c": "why"})
    things.cant_change = ["thing box a", "thing box b", "thing c"]
    others.cant_read = ["other d", "other e"]
    # What waits is for a restore, whoever asks
    assert protected(setup.compare(), ()) == ["thing c", "other d", "other e"]
    assert protected(setup.compare(), ["thing box a"]) == ["thing box a", "thing c", "other d", "other e"]
    # What is left out on purpose needs nothing, also if a part can't be read
    setup.skip = ["thing c", "other d"]
    assert protected(setup.compare(), ()) == ["other e"]
    others.unreadable = KitrollError("why")
    assert protected(setup.compare(), ()) == ["other e"]


# Another Mac's folder in the place of this Mac


@pytest.fixture
def two(tmp_path: Path) -> tuple[Shelf, Path, Path]:
    """A part, and the folders of another Mac and of this one. This Mac itself can't be read: nobody may ask it."""
    shelf = Shelf({})
    shelf.unreadable = AssertionError("this Mac doesn't matter")
    other, folder = tmp_path / "desktop", tmp_path / "laptop"
    shelf.store(other, [Item(f"thing {name}", "desktop's") for name in ("app a", "app b", "other", "same")])
    return shelf, other, folder


def contents(shelf: Shelf, folder: Path) -> dict[str, object]:
    return {item.name: item.value for item in shelf.load(folder)}


def test_all_that_another_mac_has_is_new_to_an_empty_folder(two: tuple[Shelf, Path, Path]) -> None:
    shelf, other, folder = two
    before = contents(shelf, other)
    found = compare_folders([shelf], other, folder, [])
    assert [(d.name, d.saved) for d in found[0].differences] == [(name, None) for name in sorted(before)]
    assert summary(found) == "4 things" and still_waiting(found) == {}
    store(found, folder)
    assert contents(shelf, folder) == before == contents(shelf, other)
    assert summary(compare_folders([shelf], other, folder, [])) == ""


def test_a_folder_with_something_in_it_gets_what_is_new_or_different_and_loses_nothing(
    two: tuple[Shelf, Path, Path],
) -> None:
    shelf, other, folder = two
    shelf.store(folder, [Item("thing app b", "mine"), Item("thing mine", "mine"), Item("thing same", "desktop's")])
    before = contents(shelf, other)
    found = compare_folders([shelf], other, folder, [])
    seen = [(d.name, d.here and d.here.value, d.saved and d.saved.value) for d in found[0].differences]
    assert seen == [
        ("thing app a", "desktop's", None),
        ("thing app b", "desktop's", "mine"),
        ("thing other", "desktop's", None),
    ]
    store(only(found, {"thing app b"}.__contains__), folder)
    assert contents(shelf, folder) == {"thing app b": "desktop's", "thing mine": "mine", "thing same": "desktop's"}
    store(only(found, lambda name: name != "thing other"), folder)
    assert contents(shelf, folder).keys() == {"thing app a", "thing app b", "thing mine", "thing same"}
    assert contents(shelf, other) == before


@pytest.mark.parametrize(
    ("skip", "left"), [("thing app a", ["app b", "other", "same"]), ("thing app", ["other", "same"])]
)
def test_what_is_skipped_isnt_taken_from_another_mac(skip: str, left: list[str], two: tuple[Shelf, Path, Path]) -> None:
    shelf, other, folder = two
    (found,) = compare_folders([shelf], other, folder, [skip])
    assert [difference.name for difference in found.differences] == [f"thing {name}" for name in left]


def test_an_item_never_shows_its_value_by_accident() -> None:
    assert SECRET not in repr(Item("setting com.example.viewer key", SECRET, SECRET))


@pytest.mark.parametrize("waits", [None, {"cup": "a step for a person"}])
def test_what_kitroll_toml_doesnt_ask_for_never_waits(waits: dict[str, str] | None, tmp_path: Path) -> None:
    shelf = Shelf({}, steps={"cup": "ask for it"})
    shelf.first = {"cup": "ask for it"}
    setup = Setup(tmp_path, shelf)
    shelf.store(setup.folder, [Item("cup", "blue"), Item("plate", "white")])
    waiting.write(setup.list, waits)
    assert "cup" not in still_waiting(setup.compare())
    assert setup.restore() == {"plate": None}
    assert setup.save() == "1 thing" and saved(setup, shelf) == {"plate": "white"}
    assert waiting.read(setup.list) == {}
