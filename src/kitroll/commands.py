"""What kitroll's commands do, from the settings repo to this Mac and back. They print through the Report they get, and
ask through the Asker."""

import json
import os
import re
import shutil
import time
from collections import Counter
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from kitroll import approved, compare, files, machine_file, waiting
from kitroll.all_parts import Mac, parts_of
from kitroll.asking import Asker
from kitroll.choosing import Choices
from kitroll.compare import Comparison, Difference, counted, never_got, still_waiting
from kitroll.errors import KitrollError
from kitroll.home import Home
from kitroll.lock import hold
from kitroll.parts import Item, Part, Result
from kitroll.progress import Progress
from kitroll.report import Report
from kitroll.runner import Runner
from kitroll.settings import Settings, with_values
from kitroll.settings_repo import MAC_FILE, SecretFound, SettingsRepo

NAME = re.compile(r"[a-z0-9][a-z0-9-]*")
EDITED = f"{MAC_FILE}: changed"  # the line about the user's own edit of it
NO_CONFIRM = "--no-confirm"  # the option to use instead of an answer about a list
APPLY_THIS = "Apply this to this Mac?"


@dataclass(frozen=True)
class Kitroll:
    """What a command works with."""

    home: Home
    settings: Settings
    user: Path  # the user's home folder
    runner: Runner
    why_not_private: Callable[[str], str | None]
    report: Report
    progress: Progress
    asker: Asker
    note: Callable[[str], None]  # says something about the run

    def repo(self, path: Path) -> SettingsRepo:
        return SettingsRepo(path, self.runner, self.why_not_private)

    @contextmanager
    def alone(self) -> Iterator[None]:
        """Keep every other kitroll waiting."""
        with hold(self.home.lock, lambda: self.note("another kitroll is running: waiting until it is done")):
            yield

    def ask_to_run(self, folder: Path, *, no_confirm: bool, approve: bool) -> Collection[str]:
        """Show the commands in this Mac's kitroll.toml that are new here or have changed, and ask whether to run them
        from now on. To call before a look, which runs none that wasn't approved. Returns the names of the items that
        they are for, if they may run now.

        approve is the user's yes. no_confirm isn't one: it is about what the list says, so with it nobody is asked.
        Without an approval the rest goes on. Either is said with --quiet too."""
        commands = {name: each for part in self._parts(folder)[0] for name, each in part.commands().items()}
        new = approved.new(self.home.approved, commands)
        if not new:
            return ()
        self.report.heading("New or changed commands in kitroll.toml")
        if approve or (self.asker.can_ask and not no_confirm):
            for name, each in new.items():
                for what, command in each:
                    self.report.warn(f"{name}: {what}", _in_full(command))
            option = f"{approved.OPTION}, which kitroll save and kitroll apply have"
            if approve or self.asker.yes("Run these on this Mac, now and from then on?", option):
                approved.add(self.home.approved, new)
                return new.keys()
        how = f"To approve them, run kitroll save or kitroll apply at a terminal, or with {approved.OPTION}"
        self.report.warn(f"not approved, so not run: {', '.join(new)}. {how}")
        return ()

    def look(self, folder: Path) -> list[Comparison]:
        """Compare this Mac with its folder in the settings repo."""
        parts, skip = self._parts(folder)
        return compare.compare(parts, folder, skip, waiting.read(self.home.waiting))

    def look_across(self, other: Path, folder: Path) -> list[Comparison]:
        """Compare this Mac, as it is now, with another Mac's folder, by its own kitroll.toml. None of it waits."""
        parts, skip = self._parts(folder)
        return compare.compare(parts, other, skip, {})

    def look_at(self, other: Path, folder: Path) -> list[Comparison]:
        """Compare another Mac's folder with this Mac's: what this Mac's would get from it."""
        parts, skip = self._parts(folder)
        return compare.compare_folders(parts, other, folder, skip)

    def _parts(self, folder: Path) -> tuple[Sequence[Part], Collection[str]]:
        """The parts of this Mac's setup, and what is left out of it, as the kitroll.toml in its folder says."""
        choices = machine_file.read(folder / MAC_FILE)
        return parts_of(Mac(self.user, self.runner, choices, self.home.approved)), choices.left_out


def add(kitroll: Kitroll, url: str, name: str | None, *, no_confirm: bool) -> None:
    """Add this Mac to the settings repo as a new one, the first or a later one: give it a folder there, and save what
    is on it now."""
    with _draft(kitroll, url) as repo:
        macs = repo.macs()
        name = _new_name(kitroll, macs, name)
        config = _config(kitroll, url, name)
        folder = _new_folder(repo, name, machine_file.NEW_TEXT.encode())
        with kitroll.progress.show("looking at this Mac"):
            found = kitroll.look(folder)
        _show(kitroll.report, found, [f"{MAC_FILE}: new"])
        # Somebody with several settings repos sees here whether this is the right one
        where = f"next to {', '.join(macs)}" if macs else "the first one in it"
        if not (no_confirm or kitroll.asker.yes(f"Add this Mac to the settings repo as {name}, {where}?", NO_CONFIRM)):
            kitroll.report.heading("Nothing was saved, and this Mac isn't set up")
            return
        _save(kitroll, repo, name, found, [f"{MAC_FILE}: new"], what="a new Mac")
        _finish(kitroll, config, {})
        mac_file = kitroll.repo(kitroll.home.repo).folder(name) / MAC_FILE
        kitroll.report.item(f"to keep config files too, list them in {mac_file}, and run kitroll save")


def setup(kitroll: Kitroll, url: str, *, source: str | None, replace: bool, name: str | None, no_confirm: bool) -> None:
    """Set up this Mac from one in the settings repo, source, and apply that. With replace it takes the place of that
    one, and uses its folder as it is from then on. With a name it is a new Mac, whose folder starts as a copy. Without
    either, it asks."""
    if not no_confirm:
        # The last question. If nobody is there to answer it, this Mac isn't set up either
        kitroll.asker.check(APPLY_THIS, NO_CONFIRM)
    with _draft(kitroll, url) as repo:
        source = _source(kitroll, repo, source)
        if name is None and not replace:
            when = _saved_when(repo.last_saved(source))
            question = f"Does this Mac replace {source}, {when}, and use its folder from now on?"
            replace = kitroll.asker.yes(question, "--replace or --name NAME")
        if replace:
            name = source
            _finish(kitroll, _config(kitroll, url, name), None)
        else:
            name = _new_name(kitroll, repo.macs(), name)
            _add_as_copy(kitroll, repo, url, name, source, no_confirm=no_confirm)
        kitroll.report.heading(f"This Mac is set up as {name}")
        # Before the apply, so that it is there after a no, Ctrl+C or an error too
        kitroll.report.item("to do the rest later, run kitroll apply")
        folder = kitroll.repo(kitroll.home.repo).folder(name)  # the clone isn't where the draft was
        _apply_folder(kitroll, folder, no_confirm=no_confirm, approve=False)


@contextmanager
def _draft(kitroll: Kitroll, url: str) -> Iterator[SettingsRepo]:
    """A clone of the settings repo to set this Mac up with. It is a draft until _finish gives it its real name, and is
    gone if that never happens. So a Mac with a clone is set up, and one where add or setup failed isn't: running it
    again starts over."""
    home = kitroll.home
    with kitroll.alone():
        if home.repo.exists():
            raise KitrollError(
                f"this Mac is set up already, with the clone in {home.repo}: kitroll save saves it, and kitroll apply "
                "gets what the settings repo has for it"
            )
        shutil.rmtree(home.draft, ignore_errors=True)  # from a run that was cut off
        repo = kitroll.repo(home.draft)
        try:
            with kitroll.progress.show("cloning the settings repo"):
                repo.clone(url)
            yield repo
        finally:
            shutil.rmtree(home.draft, ignore_errors=True)


def _source(kitroll: Kitroll, repo: SettingsRepo, named: str | None) -> str:
    """The Mac in the settings repo to set this one up from: the one that was named, the only one, or the user's
    choice."""
    macs = repo.macs()
    if not macs:
        raise KitrollError("the settings repo has no Macs in it yet: add this one as the first with kitroll add")
    if named is not None and named not in macs:
        raise KitrollError(f"the settings repo has no Mac called {named}, only {', '.join(macs)}")
    if named or len(macs) == 1:
        return named or macs[0]
    lines = [f"{number}  {mac}, {_saved_when(repo.last_saved(mac))}" for number, mac in enumerate(macs, 1)]
    _list(kitroll.report, "Macs in the settings repo", [(line, "") for line in lines])
    return macs[kitroll.asker.number("Which one is this Mac set up from?", len(macs), "--from MAC") - 1]


def _add_as_copy(kitroll: Kitroll, repo: SettingsRepo, url: str, name: str, other: str, *, no_confirm: bool) -> None:
    """Give this Mac a new folder in the settings repo, with what another Mac has there, but for what the user takes
    out. This Mac stays as it is, and all of it waits."""
    config = _config(kitroll, url, name)
    folder = _new_folder(repo, name, (repo.folder(other) / MAC_FILE).read_bytes())
    with kitroll.progress.show(f"looking at what {other} has"):
        found = kitroll.look_at(repo.folder(other), folder)
    kitroll.report.heading(f"To copy from {other}, with its {MAC_FILE}")
    choices = Choices(found, _there)
    choices.show(kitroll.report)
    if not no_confirm:
        left_out = choices.ask(kitroll.asker, "Which of these don't belong on this Mac?", NO_CONFIRM)
        found = compare.only(found, lambda item: item not in left_out)
    try:
        _save(kitroll, repo, name, found, [f"{MAC_FILE}: new"], what=f"a copy of {other}")
    except SecretFound as e:
        raise SecretFound(
            e.where,
            f"It comes from {other}. Take it out there and save that Mac, or leave it out of the copy. If it is no "
            f"secret, add that line to .gitleaksignore in the settings repo: on GitHub, or on {other} with a commit "
            "and a push. Then run this again",
        ) from None
    _finish(kitroll, config, None)


def _new_folder(repo: SettingsRepo, name: str, mac_file: bytes) -> Path:
    """Make a folder for this Mac in the settings repo, with this kitroll.toml."""
    folder = repo.folder(name)
    if folder.exists():
        raise KitrollError(f"the settings repo has a folder for {name} that kitroll didn't make: remove it first")
    files.replace(folder / MAC_FILE, mac_file, 0o644)
    return folder


def _config(kitroll: Kitroll, url: str, name: str) -> str | None:
    """The text of the settings file for this Mac. None if it says all of it already."""
    return with_values(kitroll.settings, {"repo.url": url, "machine.name": name})


def _finish(kitroll: Kitroll, config: str | None, waits: Mapping[str, str] | None) -> None:
    """Make the draft this Mac's clone, with the settings file and the waiting list that go with it. The clone comes
    last: with it, this Mac is set up, and a list from an earlier setup would count for it."""
    home = kitroll.home
    if config is not None:
        files.replace(kitroll.settings.file or home.config, config.encode())
    waiting.write(home.waiting, waits)
    home.draft.rename(home.repo)


def save(kitroll: Kitroll, *, no_confirm: bool, approve: bool) -> None:
    """Make this Mac's folder in the settings repo match the Mac. approve is about the commands in kitroll.toml."""
    with kitroll.alone():
        repo, name = _set_up(kitroll)
        with kitroll.progress.show("pulling the settings repo"):
            repo.pull(name)
            new = kitroll.ask_to_run(repo.folder(name), no_confirm=no_confirm, approve=approve)
            kitroll.progress.step("looking at this Mac")
            found = kitroll.look(repo.folder(name))
        by_hand = _by_hand(repo, name)
        _show(kitroll.report, found, by_hand)
        # Somebody who has just added a command wants to know whether it works. Later, status says so
        _not_saved(kitroll.report, {name: why for name, why in compare.gaps(found, ()).items() if name in new})
        if not by_hand and not any(difference.for_save for c in found for difference in c.differences):
            kitroll.report.heading("Nothing to save")
            with kitroll.progress.show("pushing to the settings repo"):
                repo.push(name)  # what an earlier save couldn't
            waiting.write(kitroll.home.waiting, never_got(found))
            return
        if not (no_confirm or kitroll.asker.yes("Save this to the settings repo?", NO_CONFIRM)):
            kitroll.report.heading("Nothing was saved")
            return
        _save(kitroll, repo, name, found, by_hand)
        waiting.write(kitroll.home.waiting, never_got(found))


def status(kitroll: Kitroll) -> None:
    """Show what a save would change, what waits for an apply, and what is seen and not saved. Changes nothing, and
    doesn't use the network."""
    seen = _look(kitroll)
    kitroll.report.heading(f"{seen.name}, {_saved_when(seen.last_saved)}")
    if not seen.pushed:
        kitroll.report.warn("the last save wasn't pushed: the next one pushes it")
    _show(kitroll.report, seen.found, seen.by_hand)
    if not seen.by_hand and not any(comparison.differences or comparison.problem for comparison in seen.found):
        kitroll.report.ok("this Mac and its folder are the same")
    _not_saved(kitroll.report, seen.gaps)


def status_json(kitroll: Kitroll) -> str:
    """What kitroll status --json prints. Its fields are part of the interface (docs/cli.md). It has no values."""
    seen = _look(kitroll)
    for problem in (comparison.problem for comparison in seen.found if comparison.problem):
        raise problem
    changes = [difference for c in seen.found for difference in c.differences if difference.for_save]
    return json.dumps(
        {
            "machine": seen.name,
            "last_saved": seen.last_saved.isoformat() if seen.last_saved else None,
            "pushed": seen.pushed,
            "to_save": [{"name": MAC_FILE, "change": "changed"} for _ in seen.by_hand]
            + [{"name": change.name, "change": _kind(change)} for change in changes],
            "waiting": [{"name": name, "why": why} for name, why in still_waiting(seen.found).items()],
            "not_saved": [{"name": name, "advice": advice} for name, advice in seen.gaps.items()],
        },
        indent=2,
    )


@dataclass(frozen=True)
class Seen:
    """What there is to say about this Mac."""

    name: str
    last_saved: datetime | None
    pushed: bool
    found: Sequence[Comparison]
    by_hand: Sequence[str]
    gaps: Mapping[str, str]


def _look(kitroll: Kitroll) -> Seen:
    repo, name = _set_up(kitroll)
    with kitroll.progress.show("looking at this Mac"):
        folder = repo.folder(name)
        found = kitroll.look(folder)
        unsaved = compare.gaps(found, machine_file.read(folder / MAC_FILE).left_out)
        return Seen(name, repo.last_saved(name), repo.is_pushed(), found, _by_hand(repo, name), unsaved)


def apply(kitroll: Kitroll, *, no_confirm: bool, approve: bool) -> None:
    """Make this Mac match its folder in the settings repo. It never removes what only this Mac has. approve is about
    the commands in kitroll.toml."""
    with kitroll.alone():
        repo, name = _set_up(kitroll)
        with kitroll.progress.show("pulling the settings repo"):
            repo.pull(name)
        _apply_folder(kitroll, repo.folder(name), no_confirm=no_confirm, approve=approve)


def _apply_folder(kitroll: Kitroll, folder: Path, *, no_confirm: bool, approve: bool) -> None:
    """List what this Mac's folder would change on it, ask, and do it."""
    report = kitroll.report
    kitroll.ask_to_run(folder, no_confirm=no_confirm, approve=approve)
    with kitroll.progress.show("looking at this Mac"):
        found = kitroll.look(folder)
    wanted = [difference for c in found for difference in c.differences if difference.for_apply]
    changes = [change for change in wanted if not change.step]
    _list(report, "To apply", [line for c in found for line in _to_apply(c)])
    _left_to_you(report, wanted)
    _list(report, "Only on this Mac, and not saved", [line for c in found for line in _only_here(c)])
    _problems(report, found)
    if not changes:
        report.heading("Nothing to apply")
        waiting.write(kitroll.home.waiting, never_got(found) | {change.name: change.step for change in wanted})
        return
    _to_close(report, found, {change.name for change in changes})
    if not (no_confirm or kitroll.asker.yes(APPLY_THIS, NO_CONFIRM)):
        report.heading("Nothing was applied")
        return
    _apply(kitroll, found, wanted)


def _apply(kitroll: Kitroll, found: Sequence[Comparison], wanted: Sequence[Difference]) -> None:
    """Get these of the differences on this Mac, after a backup of what that replaces, and say what came of each. What
    is left to a person only waits then."""
    report = kitroll.report
    changing = {change.name for change in wanted if not change.step}
    backup = _back_up(kitroll.home, found, changing)
    if backup:
        report.heading(f"What this replaces is in {backup}")
    if changing:
        report.heading("Applying")
    lines = {
        name: line
        for c in found
        for name, line in _lines([(d.item, "") for d in c.differences if d.name in changing], c.part.noun).items()
    }
    open_ = Counter(lines.values())  # how many items of each line nothing came of yet
    failed: dict[str, KitrollError] = {}
    later: list[str] = []

    def came_of(result: Result) -> None:
        line = lines[result.name]
        open_[line] -= 1
        if result.problem:
            failed[line] = result.problem
        elif not open_[line] and line not in failed:
            report.ok(line)
        if result.sign_out and not result.problem:
            later.append(result.name)

    # Homebrew runs sudo for some apps, which asks at the terminal by itself
    with kitroll.progress.show("applying, which may ask for your password", still=True):
        compare.apply(found, kitroll.home.waiting, came_of, {change.name for change in wanted}.__contains__)
    if failed:
        report.heading("Failed, and waiting for the next apply")
    for failure, problem in failed.items():
        _fail(report, failure, problem)
    _list(report, "Sign out and in again, for these to take effect", [(name, "") for name in later])


def compare_with(kitroll: Kitroll, other: str | None, take: Sequence[str]) -> None:
    """Show what differs between this Mac and another one's folder in the settings repo, and get what the user chooses.
    take has the names of items and groups that answer the question. Without another Mac, it lists those there are."""
    report = kitroll.report
    with kitroll.alone():
        repo, name = _set_up(kitroll)
        with kitroll.progress.show("pulling the settings repo"):
            repo.pull(name)
        macs = repo.macs()
        if other is None:
            lines = [
                f"{mac}{' (this Mac)' if mac == name else ''}, {_saved_when(repo.last_saved(mac))}" for mac in macs
            ]
            _list(report, "Macs in the settings repo", [(line, "") for line in lines])
            return
        if other == name:
            raise KitrollError(f"{name} is this Mac: kitroll status shows what differs between it and its folder")
        if other not in macs:
            raise KitrollError(f"the settings repo has no Mac called {other}, only {', '.join(macs)}")
        with kitroll.progress.show("looking at this Mac"):
            found = kitroll.look_across(repo.folder(other), repo.folder(name))
        report.heading(f"{other}, {_saved_when(repo.last_saved(other))}")
        taken = _choose(kitroll, found, other, repo.folder(name) / MAC_FILE, take)
        if taken:
            _take(kitroll, repo, name, other, taken)


def _choose(
    kitroll: Kitroll, found: Sequence[Comparison], other: str, mac_file: Path, take: Sequence[str]
) -> Collection[str]:
    """Show what differs from another Mac, and return the names of the items to take from it."""
    report = kitroll.report
    wanted = [(c.part, d.saved) for c in found for d in c.differences if d.for_apply and d.saved]
    first = {item.name: advice for part, item in wanted if (advice := part.needs_first(item))}
    offered = {item.name for _, item in wanted} - first.keys()
    choices = Choices(compare.only(found, offered.__contains__), lambda change: _line(change, to_mac=True))
    choices.show(report)
    _list(report, f"To take these, first edit {mac_file}", [(f"{name}: {text}", "") for name, text in first.items()])
    _list(report, f"On this Mac, and not on {other}", [line for c in found for line in _only_here(c)])
    _problems(report, found)
    taken: set[str] = set()
    if take:
        taken = taken.union(*(_named(found, first, name, other, mac_file) for name in take))
        _to_close(report, found, taken)
    elif kitroll.asker.can_ask:
        _to_close(report, found, offered)
        taken = choices.ask(kitroll.asker, "Which of these do you want to take?", "--take ITEM")
    if not taken:
        report.heading("Nothing was taken" if offered and not take else "Nothing to take")
    return taken


def _named(
    found: Sequence[Comparison], first: Mapping[str, str], name: str, other: str, mac_file: Path
) -> Collection[str]:
    """The items to take for a --take, by name: one by its own, or several by that of their group. What this Mac has
    already isn't among them. An error if they can't be taken. first is what needs an edit of kitroll.toml before."""
    for comparison in found:
        problem = comparison.problem
        if problem and any(compare.is_named(item, [name]) for item in comparison.saved):
            raise KitrollError(
                f"nothing was taken: kitroll can't tell whether this Mac has {name}: {problem}",
                unlogged=problem.unlogged,
            )
    names = {item.name for c in found for item in c.saved if compare.is_named(item, [name])}
    if not names:
        raise KitrollError(f"nothing was taken: {other} has nothing called {name} in its folder")
    names -= {difference.name for c in found for difference in c.differences if difference.skipped}
    if not names:
        raise KitrollError(f"nothing was taken: {name} is under skip in {mac_file}, or the app has commands there")
    if edits := [first[each] for each in sorted(names) if each in first]:
        raise KitrollError(f"nothing was taken: for {name}, first edit {mac_file}: {', '.join(edits)}")
    return names & {difference.name for c in found for difference in c.differences}


def _take(kitroll: Kitroll, repo: SettingsRepo, name: str, other: str, taken: Collection[str]) -> None:
    """Write these items of another Mac to this one's folder, save that, and then get them on this Mac. Nothing else is
    saved or applied."""
    folder, path = repo.folder(name), kitroll.home.waiting
    found = compare.only(kitroll.look_at(repo.folder(other), folder), taken.__contains__)
    waits, last_commit = waiting.read(path), repo.last_commit()
    if waits is not None:  # without a list, everything in the folder waits already
        # Before the folder has them: if this is stopped before the Mac does, a save must not take them for gone
        waiting.write(path, waits | dict.fromkeys(taken, f"taken from {other}, and not applied yet"))
    try:
        _save(kitroll, repo, name, found, _by_hand(repo, name), what=f"taken from {other}")
    except SecretFound as e:
        where = f"What isn't in {MAC_FILE} comes from {other}" if repo.edited(name) else f"It comes from {other}"
        raise SecretFound(
            e.where,
            f"{where}. Take it out there and save that Mac, or don't take it. If it is no secret, add that line to "
            f".gitleaksignore in the settings repo, and commit and push it: one for {other} doesn't count for {name}. "
            "Then run this again",
        ) from None
    finally:
        if repo.last_commit() == last_commit:  # or an apply would undo a change on this Mac that isn't saved yet
            waiting.write(path, waits)
    with kitroll.progress.show("looking at this Mac"):
        found = kitroll.look(folder)
    _problems(kitroll.report, [c for c in found if any(item.name in taken for item in c.saved)])
    wanted = [change for c in found for change in c.differences if change.for_apply and change.name in taken]
    _left_to_you(kitroll.report, wanted)
    _apply(kitroll, found, wanted)


def _back_up(home: Home, found: Sequence[Comparison], changing: Collection[str]) -> Path | None:
    """Keep what this Mac has of the items that are about to change, laid out as its folder in the settings repo. None
    if it has none of them."""
    path = home.backup / time.strftime("%Y%m%d-%H%M%S")
    while path.exists():
        path = path.with_name(f"{path.name}-2")
    for comparison in found:
        replaced = [change.here for change in comparison.differences if change.name in changing and change.here]
        if replaced:
            path.mkdir(mode=0o700, parents=True, exist_ok=True)
            comparison.part.store(path, replaced)
    return path if path.exists() else None


def _save(
    kitroll: Kitroll, repo: SettingsRepo, name: str, found: Sequence[Comparison], by_hand: Sequence[str], what: str = ""
) -> None:
    """Write what differs to this Mac's folder, commit it and push it, with what an earlier save couldn't push."""
    counted = ", ".join(filter(None, [what, compare.summary(found), MAC_FILE if EDITED in by_hand else ""]))
    lines = [*by_hand, *(_text(difference) for c in found for difference in c.differences if difference.for_save)]
    with kitroll.progress.show("looking for secrets"):
        try:
            compare.store(found, repo.folder(name))
            committed = repo.commit(name, "\n".join([f"{name}: {counted}", "", *lines, ""]))
        except BaseException:
            repo.put_back(name)  # or status would take what wasn't saved for what was
            raise
        kitroll.progress.step("pushing to the settings repo")
        repo.push(name)
    if committed:  # or the folder has all of it already, such as what another Mac has too
        kitroll.report.heading(f"Saved {name}: {counted}")


def _set_up(kitroll: Kitroll) -> tuple[SettingsRepo, str]:
    """The clone, and this Mac's name. An error if this Mac isn't set up, or not with what the settings say."""
    repo, url, name = kitroll.repo(kitroll.home.repo), kitroll.settings.repo_url, kitroll.settings.machine_name
    if not repo.path.exists():
        raise KitrollError(
            "this Mac isn't set up yet: run kitroll add <repo-url> to add it to the settings repo as a new one, or "
            "kitroll setup <repo-url> to set it up from one in there"
        )
    if name is None:
        raise KitrollError("the settings don't say which Mac this is: set machine.name (kitroll config shows them)")
    if url is not None and url != repo.url():
        raise KitrollError(f"repo.url in the settings names another repo than the one that was cloned to {repo.path}")
    if name not in repo.macs():
        raise KitrollError(f"the settings repo has no Mac called {name}: machine.name in the settings names it")
    return repo, name


def _by_hand(repo: SettingsRepo, name: str) -> list[str]:
    """The line about kitroll.toml, if the user changed it since the last save."""
    return [EDITED] if repo.edited(name) else []


def _new_name(kitroll: Kitroll, macs: Collection[str], name: str | None) -> str:
    """What a new Mac is called: the name that was given or is in the settings, or the user's answer. An error if the
    settings repo has a Mac by that name."""
    name = name or kitroll.settings.machine_name or _ask_name(kitroll)
    if not NAME.fullmatch(name):
        raise KitrollError(
            "a Mac's name has only small letters a to z, digits and dashes, and doesn't start with a dash"
        )
    if name in macs:
        raise KitrollError(
            f"the settings repo has a Mac called {name} already. If this one takes its place, run kitroll setup "
            f"<repo-url> --from {name} --replace. If not, give it another name"
        )
    return name


def _ask_name(kitroll: Kitroll) -> str:
    """What the user calls this Mac. Return takes the computer's name, as a folder can have it."""
    said = os.fsdecode(kitroll.runner.run(["scutil", "--get", "ComputerName"]).stdout)
    name = re.sub(r"[^a-z0-9]+", "-", re.sub("['’]", "", said.lower())).strip("-")
    return kitroll.asker.text(
        "What is this Mac called? It is the name of its folder in the repo", name or "mac", "--name"
    )


def _show(report: Report, found: Sequence[Comparison], by_hand: Sequence[str]) -> None:
    """What a save would change, what it leaves because it waits, and what can't be read."""
    _list(report, "To save", [*((line, "") for line in by_hand), *(line for c in found for line in _to_save(c))])
    _list(report, "Waiting for an apply", [line for c in found for line in _waiting(c)])
    _problems(report, found)


def _to_save(found: Comparison) -> Iterable[tuple[str, str]]:
    """The lines for what a save changes. What it adds has one for each item, also in a group that is only taken as a
    whole: here the user sees what of an app gets in the repo."""
    changes = [change for change in found.differences if change.for_save]
    leaving = [(change.item, _kind(change)) for change in changes if change.here is None]
    lines = _lines(leaving, found.part.noun)
    return dict.fromkeys((lines[change.name], "") if change.name in lines else _line(change) for change in changes)


def _waiting(found: Comparison) -> Iterable[tuple[str, str]]:
    """The lines for what waits for an apply, each with why."""
    saved = {item.name: item for item in found.saved}
    lines = _lines([(saved[name], why) for name, why in found.waiting.items()], found.part.noun)
    return dict.fromkeys((line, _to_set(saved[name])) for name, line in lines.items())


def _to_apply(found: Comparison) -> Iterable[tuple[str, str]]:
    """The lines for what an apply changes."""
    changes = [change for change in found.differences if change.for_apply and not change.step]
    lines = _lines([(change.item, "") for change in changes], found.part.noun)
    return dict.fromkeys(
        _line(change, to_mac=True) if lines[change.name] == change.name else (lines[change.name], "")
        for change in changes
    )


def _only_here(found: Comparison) -> Iterable[tuple[str, str]]:
    """The lines for what this Mac has and the folder doesn't."""
    lines = _lines([(change.item, "") for change in found.differences if change.saved is None], found.part.noun)
    return dict.fromkeys((line, "") for line in lines.values())


def _lines(items: Iterable[tuple[Item, str]], noun: str) -> dict[str, str]:
    """The line for each of these items, by its name: the name, and what there is to say about it. Those of a group that
    is only taken as a whole, such as an app's settings, share one with how many they are. There can be hundreds."""
    groups: dict[tuple[str, str], list[str]] = {}
    for item, said in items:
        groups.setdefault((item.group if item.whole else item.name, said), []).append(item.name)
    lines: dict[str, str] = {}
    for (group, said), names in groups.items():
        line = names[0] if len(names) == 1 else f"{group}: {counted(len(names), noun)}"
        lines |= dict.fromkeys(names, f"{line}: {said}" if said else line)
    return lines


def _to_close(report: Report, found: Sequence[Comparison], names: Collection[str]) -> None:
    """Name the apps that keep some of these items from this Mac for as long as they run."""
    lines = [line for c in found for line in c.part.to_close([d.item for d in c.differences if d.name in names])]
    if lines:
        report.heading("Close these first, or their settings will wait")
    for line in lines:
        report.warn(line)


def _list(report: Report, heading: str, lines: Sequence[tuple[str, str]]) -> None:
    """A heading with a line for each text and its value, if there are any."""
    if lines:
        report.heading(heading)
    for text, value in lines:
        report.item(text, value)


def _left_to_you(report: Report, wanted: Sequence[Difference]) -> None:
    """What a person has to do for this Mac to get what its folder has."""
    items = [change.saved for change in wanted if change.saved and change.step]
    _list(report, "Left to you", [(f"{item.name}: {item.step}", _to_set(item)) for item in items])


def _not_saved(report: Report, gaps: Mapping[str, str]) -> None:
    """What is seen on this Mac and isn't saved, with what to do about each."""
    if gaps:
        report.heading("Seen, not saved")
    for name, advice in gaps.items():
        report.warn(f"{name}: {advice}")


def _problems(report: Report, found: Sequence[Comparison]) -> None:
    for comparison in found:
        if comparison.problem:
            _fail(report, f"{comparison.part.noun}s were left alone", comparison.problem)


def _text(change: Difference) -> str:
    """What a save does with an item. Without its value, so that it can be logged and committed."""
    return f"{change.name}: {_kind(change)}"


def _kind(change: Difference) -> str:
    if change.skipped:
        return "under skip"
    if change.here is None:
        return "gone"
    return "new" if change.saved is None else "changed"


def _line(change: Difference, *, to_mac: bool = False) -> tuple[str, str]:
    """What a save adds or changes, or an apply with to_mac: a text that can be logged, and the value apart."""
    old, new = (change.here, change.saved) if to_mac else (change.saved, change.here)
    assert new  # what leaves the folder has its line from _lines
    if old is None:
        return f"{change.name}: new", new.shown
    if not (old.shown and new.shown):
        return f"{change.name}: changed", ""
    return change.name, f"{old.shown} -> {new.shown}"


def _in_full(command: str) -> str:
    """A command as it is, to read before it runs. A character that isn't seen, or that the terminal would act on, is
    written out: with one, a command could look like another. Only the first line starts where those of a report do."""
    shown = "".join(c if c.isprintable() or c == "\n" else c.encode("unicode_escape").decode() for c in command)
    return shown.replace("\n", "\n" + " " * 8)


def _there(change: Difference) -> tuple[str, str]:
    """What another Mac has: the item, and its value apart."""
    return change.name, change.here.shown if change.here else ""


def _to_set(item: Item) -> str:
    """The value that a person has to set for an item that is left to them, to show after what they have to do. An item
    without a value, such as an app to download, has none to set."""
    return item.shown if item.step and item.value is not None else ""


def _saved_when(last_saved: datetime | None) -> str:
    return f"last saved {_ago(datetime.now(UTC) - last_saved)}" if last_saved else "never saved"


def _ago(passed: timedelta) -> str:
    for unit, seconds in (("day", 86400), ("hour", 3600), ("minute", 60)):
        count = int(passed.total_seconds() // seconds)
        if count > 0:
            return f"{count} {unit}{'' if count == 1 else 's'} ago"
    return "just now"


def _fail(report: Report, text: str, problem: KitrollError) -> None:
    report.fail(f"{text}: {problem}", problem.unlogged.lstrip(":\n"))
