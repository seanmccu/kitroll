"""The settings of apps that only the app itself can read, such as those in its database. kitroll.toml has two commands
for such an app: save has the app write its settings to a file, and apply has it read them from one. In a Mac's folder
the file is data/<identifier>/export. kitroll keeps it as it is, and knows nothing of what is in it.

A command runs only once the user has seen and approved it on this Mac (approved.py). Neither a command nor a file is
ever logged."""

import logging
import tempfile
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path

from kitroll import approved, files, toml_file
from kitroll.app_settings import installed
from kitroll.errors import KitrollError
from kitroll.machine_file import App, MachineFile
from kitroll.parts import Commands, Item, Result
from kitroll.runner import CommandFailed, Hidden, Runner, TimedOut
from kitroll.saved_settings import DATA

KIND = "export"
FILE = "export"  # what the file is called in the folder of its app
VARIABLE = "KITROLL_FILE"  # what tells a command where the file is
SECONDS = 60  # how long a command may take

NOT_HERE = "the app isn't in /Applications"
NOT_APPROVED = (
    "its commands in kitroll.toml are new on this Mac or have changed, so they weren't run. kitroll save and kitroll "
    f"apply show them in full and run them once you approve them, at a terminal or with {approved.OPTION}"
)

_log = logging.getLogger(__name__)


class AppCommands:
    noun = "app export"

    def __init__(self, home: Path, runner: Runner, choices: MachineFile, approvals: Path) -> None:
        self._home, self._runner, self._approvals = home, runner, approvals
        # Without what is under skip: only leaving out what comes of a command would still run it
        self._apps = {
            identifier: app
            for identifier, app in choices.apps.items()
            if app.save and app.apply and _name(identifier) not in choices.skip
        }
        self._unsure: dict[str, str] = {}  # what the last read couldn't get from its app, and why
        self._not_here: dict[str, str] = {}  # and what it couldn't, since the app isn't on this Mac
        self._folder = Path()  # the Mac's folder that was loaded last

    def commands(self) -> Mapping[str, Commands]:
        return {_name(identifier): _pair(app) for identifier, app in self._apps.items()}

    def read(self) -> list[Item]:
        self._unsure, self._not_here = {}, {}
        items = []
        here, new = installed(), self._new()
        for identifier, app in self._apps.items():
            name = _name(identifier)
            if identifier not in here:
                self._not_here[name] = f"it has commands in kitroll.toml, and {NOT_HERE}"
            elif name in new:
                self._unsure[name] = NOT_APPROVED
            else:
                try:
                    items.append(Item(name, self._export(name, app)))
                except KitrollError as e:
                    self._unsure[name] = str(e)
        return items

    def _new(self) -> Mapping[str, Commands]:
        """The commands that may not run yet."""
        return approved.new(self._approvals, self.commands())

    def _export(self, name: str, app: App) -> bytes:
        with _throwaway() as file:
            self._run(name, "save", app.save, file)
            content = file.read_bytes() if file.is_file() else b""
        if not content:  # also an empty one: an app that has settings writes something
            raise KitrollError(f"its save command left nothing in ${VARIABLE}")
        return content

    def to_close(self, items: Sequence[Item]) -> Sequence[str]:
        return ()  # whether an app has to be closed for its commands, only the user knows

    def apply(self, items: Sequence[Item]) -> Iterator[Result]:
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
        with _throwaway() as file:  # a copy, so that no command can change the settings repo
            file.write_bytes(_content(item))
            try:
                self._run(item.name, "apply", app.apply, file)
            except KitrollError as e:
                path = _path(self._folder, _identifier(item))
                raise KitrollError(f"{e}. To import it by hand, the file is {path}", unlogged=e.unlogged) from None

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

    def load(self, folder: Path) -> list[Item]:
        self._folder = folder
        items = []
        for path in _files(folder):
            # A compare copies what is there to this Mac's folder, and a link can lead to any file of the user's
            if path.is_symlink() or path.parent.is_symlink():
                raise KitrollError(f"{path}: kitroll doesn't take a link. Remove it from the settings repo")
            missing = self._missing(path.parent.name)
            step = f"{missing} in kitroll.toml" if missing else ""
            items.append(Item(_name(path.parent.name), path.read_bytes(), step=step))
        return items

    def _missing(self, identifier: str) -> str | None:
        """What kitroll.toml needs before kitroll can do something with what this app exported."""
        if identifier in self._apps:
            return None
        return f"add save and apply under [app.{toml_file.quote_key(identifier)}]"

    def store(self, folder: Path, items: Sequence[Item]) -> None:
        new = {_path(folder, _identifier(item)): _content(item) for item in items}
        for path in set(_files(folder)) - new.keys():
            path.unlink()
        for path, content in new.items():
            files.replace(path, content, 0o644)

    def gaps(self) -> Mapping[str, str]:
        return self._unsure | self._not_here

    def why_unsure(self, item: Item) -> str | None:
        return self._unsure.get(item.name)

    def needs_first(self, item: Item) -> str | None:
        return self._missing(_identifier(item))


@contextmanager
def _throwaway() -> Iterator[Path]:
    """A path for a file in a folder that only the user can read, and that is gone afterwards with all that is in it."""
    with tempfile.TemporaryDirectory(prefix="kitroll-", ignore_cleanup_errors=True) as folder:
        yield Path(folder) / FILE


def _pair(app: App) -> Commands:
    return [(what, command) for what, command in (("save", app.save), ("apply", app.apply)) if command]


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
