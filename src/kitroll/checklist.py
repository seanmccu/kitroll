"""The checklist: what is left to a person on this Mac, as one list. The parts say what that is, with their items and
for those that wait for a restore, and this module knows none of them by name. It prints nothing and opens nothing."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from kitroll.compare import Comparison, counted, is_named
from kitroll.parts import Item, Place, Step

RESTORE = "run kitroll restore"


@dataclass(frozen=True)
class Entry:
    """One step of the list. It can be about several items, or be one of the user's own."""

    todo: str = ""  # what to do
    lines: tuple[tuple[str, str], ...] = ()  # more about it, each with the value to set, which is never logged
    opens: Place | None = None
    own: str = ""  # what the user wrote, in place of all the others. It is never logged


def entries(found: Sequence[Comparison], own: Sequence[str], access: Sequence[Step] = ()) -> list[Entry]:
    """What is left to a person, in the order of the parts, and then the user's own steps in theirs. access is what to
    do for what needs_access has. It goes with the first part that needs it.

    In a part, what a restore needs first comes before what it never does, such as the App Store before the downloads.
    The next restore is a step too, unless it would only fail again. It comes after the steps of the last part of which
    something waits for it, since those of the parts after that can need what it gets."""
    left: list[tuple[Step, str]] = []
    counts: list[str] = []
    before = 0  # how many steps come before the next restore
    for comparison in found:
        if access and needs_access([comparison]):
            left += ((step, "") for step in access)
            access = ()
        waits = _waits(comparison)
        steps = {} if comparison.problem else comparison.part.to_do(waits)
        left += ((step, "") for step in steps.values())
        left += _left(comparison)
        for_restore = [item for item, _ in waits if item.name not in steps or steps[item.name].then_restore]
        if waits:
            before = len(left)
        if for_restore:
            counts.append(counted(len(for_restore), comparison.part.noun))
    if counts:
        left.insert(before, (Step(RESTORE, f"to get what waits for it: {', '.join(counts)}"), ""))
    return [*_together(left), *(Entry(own=text.strip()) for text in own if text.strip())]


def needs_access(found: Sequence[Comparison]) -> list[str]:
    """What waits for a restore that can't get it without Full Disk Access, by the names of items or groups."""
    names = []
    for comparison in found:
        items = [item for item, _ in _waits(comparison)]
        if items and not comparison.problem:
            protected = comparison.part.protected(items)
            names += [name for name in protected if any(is_named(item, [name]) for item in items)]
    return names


def _waits(found: Comparison) -> list[tuple[Item, str]]:
    """What of a part waits for a restore, each with why, but for what a person does. Not what the part only can't tell:
    this Mac had that, and a restore would put back what is older."""
    return [
        (item, found.waiting[item.name])
        for item in found.saved
        if item.name in found.waiting and item.name not in found.unsure and not item.step
    ]


def _left(found: Comparison) -> list[tuple[Step, str]]:
    """The steps of one part for what a restore never does, each with the value to set. Only what this Mac has for sure
    is left out, so if the part can't read this Mac, all are in it."""
    if found.problem:
        items = [item for item in found.saved if not is_named(item, found.skip)]
    else:
        items = [change.saved for change in found.differences if change.for_restore and change.saved]
    return [(item.step, item.to_set) for item in items if item.step]


def _together(steps: Iterable[tuple[Step, str]]) -> list[Entry]:
    """One entry for all steps that open the same place, or else that have the same todo."""
    groups: dict[Place | str, list[tuple[Step, str]]] = {}
    for step, value in steps:
        groups.setdefault(step.opens or step.todo, []).append((step, value))
    return [_entry(group) for group in groups.values()]


def _entry(steps: Sequence[tuple[Step, str]]) -> Entry:
    todos = dict.fromkeys(step.todo for step, _ in steps)
    # With several things to do in one place, each line says which one it is about
    lines = dict.fromkeys((step.about if step.about and len(todos) == 1 else step.text, value) for step, value in steps)
    todo, opens = " and ".join(todos), steps[0][0].opens
    shown = [line for line in lines if line != (todo, "")]
    if opens and opens.then:
        shown.append((opens.then, ""))
    return Entry(todo, tuple(shown), opens)
