"""The apps that run on this Mac, and quitting one for as long as its settings are changed: an app that runs would write
its own settings over those.

The Mac can have no screen, and the app that is quit can be the one that the connection to it goes through, such as a
remote desktop server or a VPN. So nothing here waits for somebody at the screen, and an app that was quit is started
again whatever happens in between."""

import json
import logging
import os
import shlex
import signal
import sys
import time
from collections.abc import Iterable, Iterator, Sequence
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from pathlib import Path

from kitroll.errors import KitrollError
from kitroll.runner import Runner

QUIT_SECONDS = 60  # how long an app may take to save what it has open and quit
START_WAITS = (0.5, 2, 5)  # seconds to wait after each try to start it again. One that crashes is gone by then
LOOK_SECONDS = 0.5  # the time between two looks at what runs
PROGRAM_SECONDS = 30  # how long each program here may take

# What macOS sets for an app and all that the app starts, such as a shell. It isn't documented
STARTED_BY = "__CFBundleIdentifier"

LIST = """
ObjC.import("AppKit");
function run() {
  const apps = $.NSWorkspace.sharedWorkspace.runningApplications.js;
  return JSON.stringify(apps.filter(app => !app.bundleIdentifier.isNil() && !app.bundleURL.isNil()).map(app => ({
    process: app.processIdentifier, identifier: app.bundleIdentifier.js, path: app.bundleURL.path.js})));
}
"""
# It asks for no permission, which nobody could give without a screen. Not with AppleScript's quit, which goes to only
# one of an app's copies, and waits for an answer from an app that asks something first
QUIT = """
ObjC.import("AppKit");
function run(processes) {
  for (const process of processes) {
    const app = $.NSRunningApplication.runningApplicationWithProcessIdentifier(Number(process));
    if (!app.isNil()) app.terminate;
  }
}
"""

# Without env -i, the app gets kitroll's own environment, such as that of an SSH session. With it, macOS gives it the
# one that it gives every app. -g is for behind what is in front
OPEN = ("env", "-i", "open", "-g")

_log = logging.getLogger(__name__)


@dataclass(frozen=True)
class RunningApp:
    identifier: str
    path: Path  # where it runs from
    process: int
    has_kitroll: bool  # whether kitroll runs in it, as in a terminal. It can't be quit then

    @property
    def name(self) -> str:
        return self.path.stem


class NotStarted(KitrollError):
    """An app that kitroll quit isn't running again. Everything else was done, unless the message says otherwise."""


def running(runner: Runner) -> list[RunningApp]:
    """The apps that run in the user's session, also those without a window or a place in the Dock. One that runs more
    than once is here for each time."""
    around = _around_kitroll(runner)
    started_by = os.environ.get(STARTED_BY)
    return [
        RunningApp(
            app["identifier"],
            Path(app["path"]),
            app["process"],
            app["identifier"] == started_by
            or app["process"] in around
            or any(program.startswith(f"{app['path']}/") for program in around.values()),
        )
        for app in json.loads(_osascript(runner, LIST))
    ]


@contextmanager
def closed(runner: Runner, identifier: str, *, may_quit: bool = True) -> Iterator[None]:
    """Quit an app, and start it again once the work inside is done, or has failed. An app that doesn't run isn't
    started either.

    Every copy of it is quit, since they share their settings. Then one is started from each place that one ran from.

    Raises a KitrollError before the work if the app can't be quit, or if it runs without may_quit, and NotStarted after
    it if the app isn't running again. Ctrl+C only counts once the app is back. Don't yield from a generator inside
    this: whoever uses that could leave it, and the app, as it is."""
    apps = [app for app in running(runner) if app.identifier == identifier]
    if not apps:
        yield
        return
    name = apps[0].name
    if any(app.has_kitroll for app in apps):
        raise KitrollError(
            f"kitroll runs in {name}, so it can't quit it to change its settings. Run kitroll in another terminal, or "
            "over SSH"
        )
    if not may_quit:
        raise KitrollError(
            f"{name} is running, and wasn't yet when kitroll listed the apps that it quits. Run kitroll again"
        )
    if gone := [app.path for app in apps if not app.path.exists()]:
        raise KitrollError(
            f"{name} runs from {gone[0]}, which isn't there any more, so kitroll couldn't start it again. Quit it "
            "yourself, and run kitroll again"
        )
    with _ctrl_c_waits():
        try:
            _quit(runner, apps)
            yield
        finally:
            if left := _start(runner, apps):
                raise _not_started(name, left[0], sys.exception())


def _quit(runner: Runner, apps: Sequence[RunningApp]) -> None:
    """Ask an app to quit, as its own menu does, and wait until it's gone. It can save what it has open first, and isn't
    killed."""
    _log.info(f"quitting {apps[0].path}")
    _osascript(runner, QUIT, *(str(app.process) for app in apps))
    late = time.monotonic() + QUIT_SECONDS
    # By its identifier: something can start it again at once, such as launchd
    while any(app.identifier == apps[0].identifier for app in running(runner)):
        if time.monotonic() >= late:
            raise KitrollError(
                f"{apps[0].name} didn't quit within {QUIT_SECONDS} s, so its settings stay as they were. It can "
                "be asking about unsaved changes, or something starts it again at once. Quit it yourself, and run "
                f"kitroll again. If it still quits later, start it with: {_open(apps[0].path)}"
            )
        time.sleep(LOOK_SECONDS)


def _start(runner: Runner, apps: Sequence[RunningApp]) -> list[Path]:
    """Start those of the apps that don't run any more, behind what is in front. Returns the ones that don't run after
    that either."""
    left = _not_running(runner, dict.fromkeys(app.path for app in apps))
    for seconds in START_WAITS:
        for path in left:
            _log.info(f"starting {path}")
            with suppress(KitrollError):  # it's tried again
                runner.run([*OPEN, str(path)], timeout=PROGRAM_SECONDS, check=False)
        if left:
            time.sleep(seconds)
            left = _not_running(runner, left)
    return left


def _not_running(runner: Runner, paths: Iterable[Path]) -> list[Path]:
    try:
        here = {app.path for app in running(runner)}
    except KitrollError:  # then rather start one that runs, which does nothing, than leave one closed
        here = set()
    return [path for path in paths if path not in here]


def _not_started(name: str, path: Path, error: BaseException | None) -> NotStarted:
    """What to tell the user, after the error that the work inside ended with, if any."""
    known = isinstance(error, KitrollError | OSError)  # the text of another one can have a value in it
    return NotStarted(
        (f"{error}. " if known else "")
        + f"{name} isn't running any more: kitroll quit it, and couldn't start it again. Start it with: "
        + _open(path)
    )


def _open(path: Path) -> str:
    """The command that starts an app, for the user. It works over SSH too."""
    return shlex.join(["open", str(path)])


@contextmanager
def _ctrl_c_waits() -> Iterator[None]:
    """Let Ctrl+C stop kitroll only after the work inside. It then says what an app that isn't running needs."""
    pressed = False

    def press(*_: object) -> None:
        nonlocal pressed
        pressed = True

    before = signal.signal(signal.SIGINT, press)
    try:
        yield
    finally:
        signal.signal(signal.SIGINT, before)
        if pressed:
            error = sys.exception()
            raise KeyboardInterrupt(*([str(error)] if isinstance(error, NotStarted) else []))


def _around_kitroll(runner: Runner) -> dict[int, str]:
    """The processes that kitroll runs in, such as a shell and the terminal's app, each with its program."""
    printed = runner.run(["ps", "-axo", "pid=,ppid=,comm="], timeout=PROGRAM_SECONDS).stdout.decode("utf-8", "replace")
    processes = {}
    for line in printed.splitlines():
        process, parent, *program = line.split(None, 2)
        processes[int(process)] = int(parent), "".join(program)
    around = {}
    at = os.getpid()
    while at in processes:
        parent_of_it, around[at] = processes.pop(at)
        at = parent_of_it
    return around


def _osascript(runner: Runner, script: str, *arguments: str) -> bytes:
    """Run a script. It goes in as input, since the log has every argument."""
    command = ["osascript", "-l", "JavaScript", "-", *arguments]
    return runner.run(command, input=script.encode(), timeout=PROGRAM_SECONDS).stdout
