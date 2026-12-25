"""The checklist: what is left to a person on this Mac, as one list. The parts say what that is, with their items, and
this module knows none of them by name. It prints nothing and opens nothing."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from kitroll.compare import Comparison, is_named
from kitroll.parts import Place, Step


@dataclass(frozen=True)
class Entry:
    """One step of the list. It can be about several items, or be one of the user's own."""

    todo: str = ""  # what to do
    lines: tuple[tuple[str, str], ...] = ()  # more about it, each with the value to set, which is never logged
    opens: Place | None = None
    own: str = ""  # what the user wrote, in place of all the others. It is never logged


def entries(found: Sequence[Comparison], own: Sequence[str]) -> list[Entry]:
    """What is left to a person, in the order of the parts, and then the user's own steps in theirs."""
    left = [step for comparison in found for step in _left(comparison)]
    return [*_together(left), *(Entry(own=text.strip()) for text in own if text.strip())]


def _left(found: Comparison) -> list[tuple[Step, str]]:
    """The steps of one part, each with the value to set. Only what this Mac has for sure is left out, so if the part
    can't read this Mac, all are in it."""
    if found.problem:
        items = [item for item in found.saved if not is_named(item, found.skip)]
    else:
        items = [change.saved for change in found.differences if change.for_apply and change.saved]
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
