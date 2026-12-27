"""What is left when kitroll is stopped by a signal: its terminal was closed, the connection dropped, or somebody used
kill."""

import fcntl
import os
import pty
import signal
import subprocess
import sys
import time
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from typing import Any

import pytest
from brew import INSTALL, Brew
from bundles import install
from macs import URL, GitHub, Machine, Programs

from kitroll import approved, cli, waiting
from kitroll.runner import Completed, SubprocessRunner

Capture = pytest.CaptureFixture[str]
SIGNALS = (signal.SIGINT, signal.SIGHUP, signal.SIGTERM)
VIEWER = "com.example.viewer"


@pytest.fixture(autouse=True)
def the_signals_are_as_before() -> Iterator[None]:
    """After every test: a kitroll that ended may leave none of its own."""
    before = [signal.getsignal(each) for each in SIGNALS]
    yield
    assert [signal.getsignal(each) for each in SIGNALS] == before


@pytest.fixture
def github(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> GitHub:
    return GitHub(tmp_path, monkeypatch)


@pytest.fixture
def desktop(github: GitHub, capsys: Capture) -> Machine:
    """A Mac that saved a config file."""
    mac = Machine(github, "desktop")
    assert mac.run("add", URL, "--name", "desktop", "--no-confirm") == 0
    mac.write(".zprofile", "export A=1\n")
    mac.keep(".zprofile")
    assert mac.run("save", "--no-confirm") == 0
    capsys.readouterr()
    return mac


def before(patch: pytest.MonkeyPatch, runner: type[Any], do: Callable[[Sequence[str]], object]) -> None:
    """Do this before each program that the stand-in runs."""
    run = runner.run

    def first(self: Any, args: Sequence[str], **options: Any) -> Completed:
        do(args)
        done: Completed = run(self, args, **options)
        return done

    patch.setattr(runner, "run", first)


def send(*signals: signal.Signals) -> None:
    for each in signals:
        os.kill(os.getpid(), each)


@pytest.mark.parametrize("sent", [signal.SIGHUP, signal.SIGTERM])
def test_what_a_restore_did_before_it_was_stopped_doesnt_wait_any_more(
    sent: signal.Signals, github: GitHub, desktop: Machine, monkeypatch: pytest.MonkeyPatch, capsys: Capture
) -> None:
    desktop.brew.here = ['brew "gh"']
    assert desktop.run("save", "--no-confirm") == 0
    new = Machine(github, "new")
    assert new.run("restore", URL, "--name", "desktop", typed="n\n") == 0
    capsys.readouterr()
    with monkeypatch.context() as patch:
        # The long part. The config files are done
        before(patch, Brew, lambda args: send(sent) if args[1:] == INSTALL else None)
        assert new.run("restore", "--no-confirm") == 130
    assert capsys.readouterr().err == "kitroll: stopped\n" and " INFO exit 130\n" in new.log()
    assert (new.user / ".zprofile").read_text() == "export A=1\n" and new.brew.here == []
    assert (waiting.read(new.home.waiting) or {}).keys() == {"brew gh"}
    # The user connects again, changes the file that the restore wrote, and saves
    new.write(".zprofile", "export A=2\n")
    assert new.run("save", "--no-confirm") == 0
    assert github.files("desktop")["files/.zprofile"] == "export A=2\n"


def test_more_signals_dont_stop_the_cleanup(
    github: GitHub, desktop: Machine, monkeypatch: pytest.MonkeyPatch, capsys: Capture
) -> None:
    """A shell that ends with its terminal sends one too, to kitroll and to the git that puts the folder back."""
    github.edit("machines/attic/kitroll.toml", "")
    github.edit("machines/attic/files/.zprofile", "the attic's\n")
    desktop.write(".zprofile", "mine, not saved yet\n")
    cleaning: list[Sequence[str]] = []

    def drop(args: Sequence[str]) -> None:
        if cleaning:
            send(signal.SIGHUP, signal.SIGTERM)
            SubprocessRunner().run(["/bin/sh", "-c", "kill -HUP $$; kill -INT $$"])
        if cleaning or args[0] == "gitleaks":
            cleaning.append(args)
        if len(cleaning) == 1:
            send(signal.SIGHUP)

    with monkeypatch.context() as patch:
        before(patch, Programs, drop)
        assert desktop.run("compare", "attic", "--take", "file .zprofile") == 130
    assert len(cleaning) > 1 and waiting.read(desktop.home.waiting) == {}
    assert desktop.run("save", "--no-confirm") == 0
    assert github.files("desktop")["files/.zprofile"] == "mine, not saved yet\n"


def test_a_signal_that_is_ignored_already_stops_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    """As under nohup."""
    monkeypatch.setattr(cli, "run", lambda *_: send(signal.SIGHUP))
    handler = signal.signal(signal.SIGHUP, signal.SIG_IGN)
    try:
        assert cli.main(["config"]) == 0
        assert signal.getsignal(signal.SIGHUP) == signal.SIG_IGN
    finally:
        signal.signal(signal.SIGHUP, handler)


def test_a_program_that_has_the_terminal_is_stopped_with_kitroll(
    waits: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """kill reaches only kitroll, and an editor would stay on the screen."""
    stopped = tmp_path / "stopped"
    code = (
        "import os, signal, sys, time\n"
        "signal.signal(signal.SIGTERM, lambda *_: (open(sys.argv[1], 'w').close(), sys.exit()))\n"
        "while not os.path.exists(sys.argv[2]) and os.getppid() != 1: time.sleep(0.05)\n"  # until kitroll waits
        "os.kill(os.getppid(), signal.SIGTERM); time.sleep(30)"
    )
    edit = [sys.executable, "-c", code, str(stopped), str(waits)]
    monkeypatch.setattr(cli, "run", lambda *_: SubprocessRunner().hand_over(edit))
    assert cli.main(["config"]) == 130
    eventually(stopped.exists)


# kitroll status in a process of its own, with the stand-ins, in the terminal that it gets as its input
IN_A_TERMINAL = """
import fcntl, sys, termios
from pathlib import Path
fcntl.ioctl(0, termios.TIOCSCTTY, 0)
sys.path.insert(0, sys.argv[1])
from macs import Programs
from kitroll import apps, cli, permissions, preferences
home = Path(sys.argv[2])
cli.SubprocessRunner, cli.why_not_private = Programs, lambda _: None
apps.APPLICATIONS, preferences.HOME = home / "Applications", home
permissions.RECORD = home / "no-record.db"
sys.exit(cli.main(["status"]))
"""


def test_a_closed_terminal_leaves_no_export_and_no_command_behind(desktop: Machine, tmp_path: Path) -> None:
    """The system sends the signal here, and kitroll can't print any more."""
    install(desktop.applications, "Viewer", VIEWER)
    held, started, temporary = tmp_path / "held", tmp_path / "started", tmp_path / "temporary"
    held.touch()
    temporary.mkdir()
    # It holds a lock for as long as it runs
    hold = f"import fcntl, time; f = open('{held}'); fcntl.flock(f, 2); open('{started}', 'w'); time.sleep(30)"
    save = f'echo made-up-license > "$KITROLL_FILE"; exec "{sys.executable}" -c "{hold}"'
    with (desktop.folder / "kitroll.toml").open("a") as file:
        file.write(f"[app.\"{VIEWER}\"]\nsave = '''{save}'''\nrestore = 'true'\n")
    approved.add(desktop.home.approved, {f"export {VIEWER}": [("save", save), ("restore", "true")]})

    ours, theirs = pty.openpty()
    with subprocess.Popen(
        [sys.executable, "-c", IN_A_TERMINAL, str(Path(__file__).parent), str(desktop.user)],
        env=os.environ | {"HOME": str(desktop.user), "TMPDIR": str(temporary)},
        stdin=theirs,
        stdout=theirs,
        stderr=theirs,
        start_new_session=True,
    ) as kitroll:
        os.close(theirs)
        try:
            eventually(started.exists)
            assert list(temporary.glob("kitroll-*/export"))
            os.close(ours)
            assert kitroll.wait(20) == 130
        finally:
            kitroll.kill()
    assert not list(temporary.iterdir()) and " INFO exit 130\n" in desktop.log()
    with held.open() as file:
        fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)


def eventually(done: Callable[[], bool]) -> None:
    late = time.monotonic() + 20
    while not done():
        assert time.monotonic() < late
        time.sleep(0.05)
