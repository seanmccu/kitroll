"""The core: compares a Mac with its folder in the settings repo, and makes one like the other. Which side wins is in
docs/design.md. It works on any Part, prints nothing and knows nothing of git."""

from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from types import MappingProxyType

from kitroll import waiting as waiting_list
from kitroll.errors import KitrollError
from kitroll.parts import Item, Part, Result, Step

INTERRUPTED = "the last restore stopped before it"


@dataclass(frozen=True)
class Difference:
    """An item that isn't the same on this Mac and in its folder, or that is in the folder and under skip."""

    name: str
    here: Item | None  # as this Mac has it
    saved: Item | None  # as the folder has it
    waiting: bool = False  # for a restore: this Mac never got what the folder has
    skipped: bool = False

    @property
    def item(self) -> Item:
        """The item as the folder has it, or else as this Mac does. Its name and its group are the same in both."""
        item = self.saved or self.here
        assert item
        return item

    @property
    def for_save(self) -> bool:
        """Whether a save changes the folder: it gets what this Mac has, or loses the item."""
        return self.skipped or not self.waiting

    @property
    def for_restore(self) -> bool:
        """Whether this Mac should get what the folder has, from kitroll or from a person."""
        return self.saved is not None and not self.skipped

    @property
    def step(self) -> Step | None:
        """What a person has to do for this Mac to get what the folder has. None if kitroll does it."""
        return self.saved.step if self.saved else None


@dataclass(frozen=True)
class Comparison:
    """What differs in one part."""

    part: Part
    saved: tuple[Item, ...]  # everything the folder has of this part
    differences: tuple[Difference, ...] = ()  # by name
    waiting: Mapping[str, str] = field(default_factory=dict)  # what still waits for a restore, and why
    unsure: Collection[str] = ()  # what of it waits only because the part can't tell now whether this Mac has it
    problem: KitrollError | None = None  # why this Mac can't be read. A save and a restore leave the part alone then
    skip: Collection[str] = ()  # what is left out on purpose, by the names of items and groups


def compare(
    parts: Sequence[Part], folder: Path, skip: Collection[str], waiting: Mapping[str, str] | None
) -> list[Comparison]:
    """Compare this Mac with its folder. skip has names of items and groups, and waiting is the waiting list."""
    return [_compare(part, folder, skip, waiting) for part in parts]


def _compare(part: Part, folder: Path, skip: Collection[str], waiting: Mapping[str, str] | None) -> Comparison:
    saved = {item.name: item for item in part.load(folder)}
    skipped = {name for name, item in saved.items() if is_named(item, skip)}
    why = {name: (waiting or {}).get(name, "") for name in saved if waiting is None or name in waiting}
    # What may never be in the folder isn't waited for, and what kitroll.toml doesn't ask for is no more waited for than
    # what is under skip: a save takes it out of the folder
    may_wait = {
        name: reason
        for name, reason in why.items()
        if name not in skipped and not saved[name].to_remove and not part.needs_first(saved[name])
    }
    try:
        here = {item.name: item for item in part.read() if not is_named(item, skip)}
    except (KitrollError, OSError) as e:
        problem = e if isinstance(e, KitrollError) else KitrollError(str(e))
        return Comparison(part, tuple(saved.values()), waiting=may_wait, problem=problem, skip=skip)
    # What may be here is no reason to take it out of the folder
    missing = saved.keys() - here.keys() - skipped - may_wait.keys()
    unsure = {name: reason for name in missing if (reason := part.why_unsure(saved[name]))}
    may_wait |= unsure
    differences = tuple(
        Difference(name, here.get(name), saved.get(name), name in may_wait, name in skipped)
        for name in sorted(here.keys() | saved.keys())
        if name in skipped or not _same(here.get(name), saved.get(name))
    )
    still = {difference.name: may_wait[difference.name] for difference in differences if difference.waiting}
    return Comparison(part, tuple(saved.values()), differences, still, unsure.keys(), skip=skip)


def compare_folders(parts: Sequence[Part], other: Path, folder: Path, skip: Collection[str]) -> list[Comparison]:
    """Compare another Mac's folder with this Mac's, as if this Mac had what is in the other one: here is what that has,
    and a save writes it to this Mac's folder. It only adds and changes, so what only this Mac's folder has is no
    difference. Nothing is read from this Mac, and nothing in these comparisons waits."""
    return [_compare_folders(part, other, folder, skip) for part in parts]


def _compare_folders(part: Part, other: Path, folder: Path, skip: Collection[str]) -> Comparison:
    saved = {item.name: item for item in part.load(folder)}
    there = {item.name: item for item in part.load(other) if not is_named(item, skip) and not item.to_remove}
    differences = tuple(
        Difference(name, there[name], saved.get(name))
        for name in sorted(there)
        if not _same(there[name], saved.get(name))
    )
    return Comparison(part, tuple(saved.values()), differences)


def only(comparisons: Sequence[Comparison], wanted: Callable[[str], bool]) -> list[Comparison]:
    """The same comparisons with only the differences that are wanted, by name. A save leaves the others as they are."""
    return [replace(c, differences=tuple(d for d in c.differences if wanted(d.name))) for c in comparisons]


def is_named(item: Item, names: Collection[str]) -> bool:
    """Whether one of these names is the item's own, or that of its group."""
    return item.name in names or (item.group != "" and item.group in names)


def _same(here: Item | None, saved: Item | None) -> bool:
    return here is not None and saved is not None and here.value == saved.value


def summary(comparisons: Sequence[Comparison]) -> str:
    """How much a save changes, such as "2 settings, 1 app". Empty if it changes nothing."""
    counts = [(sum(d.for_save for d in c.differences), c.part.noun) for c in comparisons]
    return ", ".join(counted(count, noun) for count, noun in counts if count)


def counted(count: int, noun: str) -> str:
    return f"{count} {noun}{'' if count == 1 else 's'}"


def gaps(comparisons: Sequence[Comparison], skip: Collection[str]) -> dict[str, str]:
    """What the parts see on this Mac and don't save, by name, with what to do about each. Not what is under skip, which
    is left out on purpose, and not what is listed as a difference already."""
    known = {difference.name for comparison in comparisons for difference in comparison.differences} | set(skip)
    found = {name: advice for comparison in comparisons for name, advice in comparison.part.gaps().items()}
    return {name: advice for name, advice in found.items() if name not in known}


def protected(comparisons: Sequence[Comparison], wanted: Collection[str]) -> list[str]:
    """What needs Full Disk Access, by the names of items or groups: what can't be read without it, and what a restore
    couldn't set of what is wanted, by name, or waits for one. Not what is under skip."""
    return [
        name
        for c in comparisons
        for name in c.part.protected([d.item for d in c.differences if d.waiting or d.name in wanted])
        if name not in c.skip
    ]


def store(comparisons: Sequence[Comparison], folder: Path) -> None:
    """Make the folder match this Mac, but for what waits."""
    for comparison in comparisons:
        changes = [difference for difference in comparison.differences if difference.for_save]
        if not changes:
            continue
        items = {item.name: item for item in comparison.saved}
        for change in changes:
            if change.here is None:  # gone from this Mac, or under skip
                del items[change.name]
            else:
                items[change.name] = change.here
        comparison.part.store(folder, [items[name] for name in sorted(items)])


def still_waiting(comparisons: Sequence[Comparison]) -> dict[str, str]:
    """What waits for a restore, and why."""
    return {name: why for comparison in comparisons for name, why in comparison.waiting.items()}


def never_got(comparisons: Sequence[Comparison]) -> dict[str, str]:
    """The waiting list after a save: without what this Mac has by now, or what the folder no longer has. What a part
    only can't tell now isn't on it. This Mac had that, and once the part can tell again, a save takes what it has."""
    unsure = {name for comparison in comparisons for name in comparison.unsure}
    return {name: why for name, why in still_waiting(comparisons).items() if name not in unsure}


def restore(
    comparisons: Sequence[Comparison],
    waiting: Path,
    keep: Callable[[Part, Sequence[Item]], None],
    on_result: Callable[[Result], None],
    wanted: Callable[[str], bool] = lambda _: True,
    held: Mapping[str, str] = MappingProxyType({}),
) -> list[Comparison]:
    """Make this Mac match its folder, but for what only this Mac has. waiting is the file of the waiting list, which
    has what is left after it. With wanted, only those items are done, by name. The others stay as they are, and what
    of them waits still does, for the same reason. What is held isn't done either, and waits, each with why.

    keep gets the items that a part is about to do, to back up what they replace. If it raises an error, the part does
    none of them. on_result gets what came of each item that kitroll can do.

    Returns the comparisons as they are after it. That is without another look at this Mac, which takes long and runs
    the user's commands again."""
    left = never_got(comparisons)
    todo: list[tuple[Part, list[Item]]] = []
    for comparison in comparisons:
        items = [d.saved for d in comparison.differences if d.for_restore and d.saved is not None and wanted(d.name)]
        left |= {item.name: item.step.text if item.step else held.get(item.name, INTERRUPTED) for item in items}
        todo.append((comparison.part, [item for item in items if not item.step and item.name not in held]))
    # Before anything changes: if this is stopped halfway, a save must not take the rest for something that is gone
    waiting_list.write(waiting, left)
    try:
        for part, items in todo:
            for result in _results(part, items, keep):
                if result.problem is None:
                    del left[result.name]
                else:
                    left[result.name] = str(result.problem)
                on_result(result)
    finally:
        waiting_list.write(waiting, left)
    return [_after(comparison, left, wanted) for comparison in comparisons]


def _after(found: Comparison, left: Mapping[str, str], wanted: Callable[[str], bool]) -> Comparison:
    """A comparison after a restore of the wanted items, with what waits then. The others differ as before."""
    waits = {item.name: left[item.name] for item in found.saved if item.name in left}
    differences = tuple(
        replace(d, waiting=d.name in waits)
        for d in found.differences
        if d.name in waits or not (d.for_restore and wanted(d.name))
    )
    return replace(found, differences=differences, waiting=waits, unsure=())


def _results(part: Part, items: Sequence[Item], keep: Callable[[Part, Sequence[Item]], None]) -> Iterator[Result]:
    """What came of each item, exactly once, also if the part stops before it said so for all of them."""
    if not items:
        return
    open_ = {item.name for item in items}
    problem = KitrollError("kitroll can't tell whether this was done")
    try:
        keep(part, items)
        for result in part.restore(items):
            open_.remove(result.name)
            yield result
    except (KitrollError, OSError) as e:
        problem = e if isinstance(e, KitrollError) else KitrollError(str(e))
    for name in sorted(open_):
        yield Result(name, problem)
