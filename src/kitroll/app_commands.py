"""The settings of apps that only the app itself can read, such as those in its database. kitroll.toml has two commands
for such an app: save has the app write its settings to a file, and restore has it read them from one. In a Mac's folder
the file is data/<identifier>/export. kitroll keeps it as it is, and knows nothing of what is in it.

A command runs only once the user has seen and approved it on this Mac (approved.py). Neither a command nor a file is
ever logged."""

import contextlib
import logging
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path

from kitroll import approved, files, toml_file
from kitroll.app_settings import installed
from kitroll.errors import KitrollError
from kitroll.machine_file import App, MachineFile
from kitroll.parts import Commands, Item, Place, Result, Step
from kitroll.runner import CommandFailed, Hidden, Runner, TimedOut
from kitroll.saved_settings import DATA

KIND = "export"
FILE = "export"  # what the file is called in the folder of its app
VARIABLE = "KITROLL_FILE"  # what tells a command where the file is
SECONDS = 60  # how long a command may take

NOT_HERE = "the app isn't in /Applications"
NOT_APPROVED = (
    "its commands in kitroll.toml are new on this Mac or have changed, so they weren't run. kitroll save and kitroll "
    f"restore show them in full and run them once you approve them, at a terminal or with {approved.OPTION}"
)

NO_ERROR = "its restore command reported no error, but"

_log = logging.getLogger(__name__)


class AppCommands:
    noun = "app export"

    def __init__(self, home: Path, runner: Runner, choices: MachineFile, approvals: Path) -> None:
        self._home, self._runner, self._approvals = home, runner, approvals
        # Without what is under skip: only leaving out what comes of a command would still run it
        self._apps = {
            identifier: app
            for identifier, app in choices.apps.items()
            if app.save and app.restore and _name(identifier) not in choices.skip
        }
        self._unsure: dict[str, str] = {}  # what the last read couldn't get from its app, and why
        self._not_here: dict[str, str] = {}  # and what it couldn't, since the app isn't on this Mac
        self._exported: dict[str, bytes] = {}  # what the last read did get
        self._folder = Path()  # the Mac's folder that was loaded last

    def commands(self) -> Mapping[str, Commands]:
        return {_name(identifier): _pair(app) for identifier, app in self._apps.items()}

    def read(self) -> list[Item]:
        self._unsure, self._not_here, self._exported = {}, {}, {}
        here, new = installed(), self._new()
        for identifier, app in self._apps.items():
            name = _name(identifier)
            if identifier not in here:
                self._not_here[name] = f"it has commands in kitroll.toml, and {NOT_HERE}"
            elif name in new:
                self._unsure[name] = NOT_APPROVED
            else:
                try:
                    self._exported[name] = self._export(name, app)
                except KitrollError as e:
                    self._unsure[name] = str(e)
        return [Item(name, content) for name, content in self._exported.items()]

    def _new(self) -> Mapping[str, Commands]:
        """The commands that may not run yet."""
        return approved.new(self._approvals, self.commands())

    def _export(self, name: str, app: App) -> bytes:
        with files.throwaway(FILE) as file:
            self._run(name, "save", app.save, file)
            content = file.read_bytes() if file.is_file() else b""
        if not content:  # also an empty one: an app that has settings writes something
            raise KitrollError(f"its save command left nothing in ${VARIABLE}")
        return content

    def to_close(self, items: Sequence[Item]) -> Sequence[str]:
        return ()  # whether an app has to be closed for its commands, only the user knows

    def restore(self, items: Sequence[Item]) -> Iterator[Result]:
        here, new = installed(), self._new()
        for item in items:
            identifier = _identifier(item)
            problem = None
            try:
                if identifier not in here:
                    raise KitrollError(NOT_HERE)
                if item.name in new:
                    raise KitrollError(NOT_APPROVED)
                self._import(item, self._apps[identifier])
            except KitrollError as e:
                problem = e
            yield Result(item.name, problem)

    def _import(self, item: Item, app: App) -> None:
        try:
            with files.throwaway(FILE) as file:  # a copy, so that no command can change the settings repo
                file.write_bytes(_content(item))
                self._run(item.name, "restore", app.restore, file)
            self._check(item.name, app)
        except KitrollError as e:
            raise KitrollError(f"{e}. {self._by_hand(_identifier(item))}", unlogged=e.unlogged) from None

    def _by_hand(self, identifier: str) -> str:
        """How the reason ends for an import that failed, and for nothing else that keeps one waiting."""
        return f"To import it by hand, the file is {_path(self._folder, identifier)}"

    def _check(self, name: str, app: App) -> None:
        """Whether the app has something else than before its import. One that asks about it on the screen can import
        nothing and report no error. The next save would then put what it still has in place of what was saved."""
        try:
            now = self._export(name, app)
        except KitrollError as e:
            raise KitrollError(f"{NO_ERROR} kitroll can't tell whether it worked: {e}", unlogged=e.unlogged) from None
        if now == self._exported.get(name):  # nothing to compare with if it couldn't export before
            raise KitrollError(f"{NO_ERROR} the app still exports what it did before")

    def _run(self, name: str, what: str, command: str | None, file: Path) -> None:
        assert command
        _log.debug(f"{name}: running its {what} command")
        shell = ["/bin/sh", "-c", Hidden(command)]
        env = {VARIABLE: str(file)}
        try:
            done = self._runner.run(shell, env=env, cwd=self._home, timeout=SECONDS, check=False)
        except TimedOut:
            raise KitrollError(
                f"its {what} command took longer than {SECONDS} s. macOS can be asking on this Mac's screen whether "
                "one app may control another: answer that there, or in System Settings > Privacy & Security > "
                "Automation, and run kitroll again"
            ) from None
        if done.returncode != 0:
            # Only what it printed as an error: on standard output, there can be a part of the file
            raise CommandFailed(f"its {what} command", f"exit {done.returncode}", done.stderr)

    def replaced(self, items: Sequence[Item]) -> list[Item]:
        """Only of an app that could export before: the others have nothing to keep, or a command that fails."""
        items = [item for item in items if item.name in self._exported]
        for item in items:
            with contextlib.suppress(KitrollError):  # what the last read got is better than nothing
                self._exported[item.name] = self._export(item.name, self._apps[_identifier(item)])
        return [Item(item.name, self._exported[item.name]) for item in items]

    def to_do(self, waits: Sequence[tuple[Item, str]]) -> Mapping[str, Step]:
        """An import that failed fails again, so it is left to the user. The others only need a restore: once the app is
        here, once its commands are approved, or because none has come to them yet."""
        here, new = installed(), self._new()
        return {
            item.name: self._import_step(identifier, here[identifier].name)
            for item, why in waits
            if (identifier := _identifier(item)) in here
            and item.name not in new
            and why.endswith(self._by_hand(identifier))
        }

    def _import_step(self, identifier: str, name: str) -> Step:
        about = f"in the app itself, since kitroll couldn't. The file is {_path(self._folder, identifier)}"
        return Step(f"import the settings of {name}", about, Place(name, identifier, app=True))

    def load(self, folder: Path) -> list[Item]:
        self._folder = folder
        items = []
        for path in _files(folder):
            # A compare copies what is there to this Mac's folder, and a link can lead to any file of the user's
            if path.is_symlink() or path.parent.is_symlink():
                raise KitrollError(f"{path}: kitroll doesn't take a link. Remove it from the settings repo")
            missing = self._missing(path.parent.name)
            step = Step(f"{missing} in kitroll.toml") if missing else None
            items.append(Item(_name(path.parent.name), path.read_bytes(), step=step))
        return items

    def _missing(self, identifier: str) -> str | None:
        """What kitroll.toml needs before kitroll can do something with what this app exported."""
        if identifier in self._apps:
            return None
        return f"add save and restore under [app.{toml_file.quote_key(identifier)}]"

    def store(self, folder: Path, items: Sequence[Item]) -> None:
        new = {_path(folder, _identifier(item)): _content(item) for item in items}
        for path in set(_files(folder)) - new.keys():
            path.unlink()
        for path, content in new.items():
            files.replace(path, content, 0o644)

    def gaps(self) -> Mapping[str, str]:
        return self._unsure | self._not_here

    def protected(self, items: Sequence[Item]) -> Sequence[str]:
        return ()

    def why_unsure(self, item: Item) -> str | None:
        return self._unsure.get(item.name)

    def needs_first(self, item: Item) -> str | None:
        return self._missing(_identifier(item))


def _pair(app: App) -> Commands:
    return [(what, command) for what, command in (("save", app.save), ("restore", app.restore)) if command]


def _files(folder: Path) -> list[Path]:
    return sorted((folder / DATA).glob(f"*/{FILE}"))


def _path(folder: Path, identifier: str) -> Path:
    return folder / DATA / identifier / FILE


def _name(identifier: str) -> str:
    return f"{KIND} {identifier}"


def _identifier(item: Item) -> str:
    return item.name.removeprefix(f"{KIND} ")


def _content(item: Item) -> bytes:
    assert isinstance(item.value, bytes)
    return item.value
