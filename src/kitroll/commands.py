"""What kitroll's commands do, from the settings repo to this Mac and back. They print through the Report they get, and
ask through the Asker."""

import os
import re
import shutil
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from kitroll import files, machine_file, waiting
from kitroll.all_parts import Mac, parts_of
from kitroll.asking import Asker
from kitroll.compare import Comparison, Difference, compare, still_waiting, store, summary
from kitroll.errors import KitrollError
from kitroll.home import Home
from kitroll.lock import hold
from kitroll.progress import Progress
from kitroll.report import Report
from kitroll.runner import Runner
from kitroll.settings import Settings, with_values
from kitroll.settings_repo import MAC_FILE, SettingsRepo

NAME = re.compile(r"[a-z0-9][a-z0-9-]*")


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

    def compare(self, folder: Path) -> list[Comparison]:
        """This Mac and its folder in the settings repo."""
        choices = machine_file.read(folder / MAC_FILE)
        parts = parts_of(Mac(self.user, self.runner, choices))
        return compare(parts, folder, choices.skip, waiting.read(self.home.waiting))


def init(kitroll: Kitroll, url: str, name: str | None, *, yes: bool) -> None:
    """Set up the first Mac: give it a folder in the settings repo, and save it there.

    All of it happens in a draft of the clone, which gets its real name as the last step. So a Mac with a clone is set
    up, and one where init failed isn't: running it again starts over."""
    home, progress = kitroll.home, kitroll.progress
    with kitroll.alone():
        if home.repo.exists():
            raise KitrollError(f"this Mac is set up already, with the clone in {home.repo}: kitroll save saves it")
        shutil.rmtree(home.draft, ignore_errors=True)  # from an init that was cut off
        repo = kitroll.repo(home.draft)
        try:
            with progress.show("cloning the settings repo"):
                repo.clone(url)
            if macs := repo.macs():
                raise KitrollError(
                    f"the settings repo has Macs in it already ({', '.join(macs)}): add this one with kitroll join"
                )
            name = _checked(name or kitroll.settings.machine_name or _ask_name(kitroll))
            config = with_values(kitroll.settings, {"repo.url": url, "machine.name": name})
            folder = repo.folder(name)
            if folder.exists():
                raise KitrollError(
                    f"the settings repo has a folder for {name} that kitroll didn't make: remove it first"
                )
            files.replace(folder / MAC_FILE, machine_file.NEW_TEXT.encode(), 0o644)
            with progress.show("looking at this Mac"):
                found = kitroll.compare(folder)
            _show(kitroll.report, found, [f"{MAC_FILE}: new"])
            if not yes and not kitroll.asker.yes(f"Save this Mac to the settings repo as {name}?", "--yes"):
                shutil.rmtree(home.draft)
                kitroll.report.heading("Nothing was saved, and this Mac isn't set up")
                return
            _save(kitroll, repo, name, found, [f"{MAC_FILE}: new"], what="a new Mac")
        except BaseException:
            shutil.rmtree(home.draft, ignore_errors=True)
            raise
        if config is not None:
            files.replace(kitroll.settings.file or home.config, config.encode())
        home.draft.rename(home.repo)
        # Last: on a Mac that isn't set up, a list would say that nothing waits in a folder it takes over later
        waiting.write(home.waiting, {})
    kitroll.report.item(
        f"to keep config files too, list them in {home.repo / folder.relative_to(home.draft) / MAC_FILE}, and run "
        "kitroll save"
    )


def save(kitroll: Kitroll, *, yes: bool) -> None:
    """Make this Mac's folder in the settings repo match the Mac."""
    with kitroll.alone():
        repo, name = _set_up(kitroll)
        with kitroll.progress.show("pulling the settings repo"):
            repo.pull(name)
            kitroll.progress.step("looking at this Mac")
            found = kitroll.compare(repo.folder(name))
        by_hand = [f"{MAC_FILE}: changed"] if repo.edited(name) else []
        _show(kitroll.report, found, by_hand)
        if not by_hand and not any(difference.for_save for c in found for difference in c.differences):
            kitroll.report.heading("Nothing to save")
            with kitroll.progress.show("pushing to the settings repo"):
                repo.push(name)  # what an earlier save couldn't
            waiting.write(kitroll.home.waiting, still_waiting(found))
            return
        if not yes and not kitroll.asker.yes("Save this to the settings repo?", "--yes"):
            kitroll.report.heading("Nothing was saved")
            return
        _save(kitroll, repo, name, found, by_hand)
        waiting.write(kitroll.home.waiting, still_waiting(found))


def _save(
    kitroll: Kitroll, repo: SettingsRepo, name: str, found: Sequence[Comparison], by_hand: Sequence[str], what: str = ""
) -> None:
    """Write what differs to this Mac's folder, commit it and push it."""
    counted = ", ".join(filter(None, [what, summary(found), "" if what or not by_hand else MAC_FILE]))
    lines = [*by_hand, *(_text(difference) for c in found for difference in c.differences if difference.for_save)]
    with kitroll.progress.show("looking for secrets"):
        try:
            store(found, repo.folder(name))
            repo.commit(name, "\n".join([f"{name}: {counted}", "", *lines, ""]))
        except BaseException:
            repo.put_back(name)  # or status would take what wasn't saved for what was
            raise
        kitroll.progress.step("pushing to the settings repo")
        repo.push(name)
    kitroll.report.heading(f"Saved {name}: {counted}")


def _set_up(kitroll: Kitroll) -> tuple[SettingsRepo, str]:
    """The clone, and this Mac's name. An error if this Mac isn't set up, or not with what the settings say."""
    repo, url, name = kitroll.repo(kitroll.home.repo), kitroll.settings.repo_url, kitroll.settings.machine_name
    if not repo.path.exists():
        raise KitrollError("this Mac isn't set up yet: run kitroll init <repo-url>")
    if name is None:
        raise KitrollError("the settings don't say which Mac this is: set machine.name (kitroll config shows them)")
    if url is not None and url != repo.url():
        raise KitrollError(f"repo.url in the settings names another repo than the one that was cloned to {repo.path}")
    if name not in repo.macs():
        raise KitrollError(f"the settings repo has no Mac called {name}: machine.name in the settings names it")
    return repo, name


def _ask_name(kitroll: Kitroll) -> str:
    """What the user calls this Mac. Return takes the computer's name, as a folder can have it."""
    said = os.fsdecode(kitroll.runner.run(["scutil", "--get", "ComputerName"]).stdout)
    name = re.sub(r"[^a-z0-9]+", "-", re.sub("['’]", "", said.lower())).strip("-")
    return kitroll.asker.text(
        "What is this Mac called? It is the name of its folder in the repo", name or "mac", "--name"
    )


def _checked(name: str) -> str:
    if not NAME.fullmatch(name):
        raise KitrollError(
            "a Mac's name has only small letters a to z, digits and dashes, and doesn't start with a dash"
        )
    return name


def _show(report: Report, found: Sequence[Comparison], by_hand: Sequence[str]) -> None:
    """What a save would change, what it leaves because it waits, and what can't be read."""
    changes = [difference for comparison in found for difference in comparison.differences if difference.for_save]
    if changes or by_hand:
        report.heading("To save")
    for line in by_hand:
        report.item(line)
    for change in changes:
        report.item(*_line(change))
    waits = still_waiting(found)
    if waits:
        report.heading("Waiting for an apply")
    for name, why in waits.items():
        report.item(f"{name}: {why}" if why else name)
    for comparison in found:
        if comparison.problem:
            _fail(report, f"{comparison.part.noun}s were left alone", comparison.problem)


def _text(change: Difference) -> str:
    """What a save does with an item. Without its value, so that it can be logged and committed."""
    if change.skipped:
        return f"{change.name}: under skip"
    if change.here is None:
        return f"{change.name}: gone"
    if change.saved is None:
        return f"{change.name}: new"
    return f"{change.name}: changed"


def _line(change: Difference) -> tuple[str, str]:
    """The same for the screen, with the value apart."""
    here, saved = change.here, change.saved
    if change.skipped or here is None or not here.shown:
        return _text(change), ""
    if saved is None:
        return _text(change), here.shown
    return change.name, f"{saved.shown} -> {here.shown}"


def _fail(report: Report, text: str, problem: KitrollError) -> None:
    report.fail(f"{text}: {problem}", problem.unlogged.lstrip(":\n"))
