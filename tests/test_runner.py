"""Running programs, and the log's line for each. The program is always this Python."""

import fcntl
import signal
import sys
import time
from collections.abc import Callable
from pathlib import Path

import pytest

from kitroll import runner
from kitroll.errors import KitrollError
from kitroll.runner import CommandFailed, Completed, Hidden, NotInstalled, SubprocessRunner

SECRET = "made-up-5ecret"

Logged = Callable[[], str]


def python(code: str, *args: str) -> list[str]:
    return [sys.executable, "-c", f"import os, sys, time; {code}", *args]


def test_a_program_gets_its_input_environment_and_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OURS", "ours")
    code = "print(sys.stdin.read(), os.environ['OURS'], os.environ['ADDED'], os.getcwd()); sys.stderr.write('é')"
    done = SubprocessRunner().run(python(code), input=b"in", env={"ADDED": "added"}, cwd=tmp_path)
    assert done == Completed(0, f"in ours added {tmp_path.resolve()}\n".encode(), "é")


def test_a_program_cant_read_kitrolls_own_input() -> None:
    assert SubprocessRunner().run(python("print(repr(sys.stdin.read()))")).stdout == b"''\n"


def test_an_exit_code_that_isnt_0_is_an_error_unless_the_caller_checks_it() -> None:
    failing = python("print('out'); sys.stderr.write('\\n'.join(map(str, range(20)))); sys.exit(3)")
    assert SubprocessRunner().run(failing, check=False).returncode == 3
    with pytest.raises(CommandFailed, match=r" failed \(exit 3\)$") as error:
        SubprocessRunner().run(failing)
    assert error.value.unlogged == ":\n" + "\n".join(map(str, range(10, 20)))  # only the end of it
    with pytest.raises(CommandFailed) as error:
        SubprocessRunner().run(python("print('out'); sys.exit(3)"))
    assert error.value.unlogged == ":\nout"


def test_a_program_that_cant_be_run_is_an_error(tmp_path: Path, logged: Logged) -> None:
    with pytest.raises(NotInstalled, match="^no-such-program isn't installed, or isn't on the PATH$"):
        SubprocessRunner().run(["no-such-program", "x"])
    with pytest.raises(CommandFailed, match=r"failed \(No such file or directory\)$"):
        SubprocessRunner().run([sys.executable], cwd=tmp_path / "gone")
    with pytest.raises(CommandFailed, match=r"failed \(Permission denied\)$"):
        SubprocessRunner().run([str(tmp_path)])
    missing, no_folder, refused = logged().splitlines()
    assert " DEBUG ran no-such-program x: not found after " in missing
    assert ": can't be run after " in no_folder and ": can't be run after " in refused


def test_each_program_gets_one_line_in_the_log(logged: Logged) -> None:
    SubprocessRunner().run(python("pass", "two words"))
    SubprocessRunner().run(python("sys.exit(3)\n# more"), check=False)
    SubprocessRunner().run(python("pass", "x" * 5000))
    passed, failed, long = logged().splitlines()
    assert " DEBUG ran " in passed and "'two words': exit 0 after " in passed and passed.endswith(" s")
    assert "# more': exit 3 after " in failed
    assert "xxx...: exit 0 after " in long and len(long) < 1100


@pytest.mark.parametrize(
    ("code", "why"),
    [("print(sys.argv[1])", ""), ("sys.exit(3)", "exit 3"), ("time.sleep(30)", "no answer after 0.5 s")],
)
def test_a_hidden_argument_is_in_no_log_and_no_error(code: str, why: str, logged: Logged) -> None:
    said = ""
    try:
        done = SubprocessRunner().run(python(code, Hidden(SECRET)), timeout=0.5 if why.startswith("no") else None)
        assert done.stdout == f"{SECRET}\n".encode()  # the program got it
    except KitrollError as error:
        said = f"{error}{error.unlogged}{error.__cause__}"
        assert f"*** failed ({why})" in said
    assert bool(said) is bool(why)
    assert " ***: " in logged() and SECRET not in logged() + said


def test_what_signs_in_to_a_host_is_hidden_in_a_url(logged: Logged) -> None:
    for url in (f"https://{SECRET}@example.com/m.git", f"ssh://you:{SECRET}@example.com/m@2.git"):
        SubprocessRunner().run(python("pass", url))
    assert "https://***@example.com/m.git: exit 0" in logged() and "ssh://***@example.com/m@2.git" in logged()
    assert SECRET not in logged()


@pytest.mark.parametrize("mark", ["/", "#", "?"])
def test_a_password_with_a_mark_that_ends_a_host_is_hidden_whole(mark: str, logged: Logged) -> None:
    """It should have been escaped in the URL."""
    SubprocessRunner().run(python("pass", f"https://you:made{mark}{SECRET}@example.com/m.git"))
    assert "https://***@example.com/m.git" in logged()
    assert "you:made" not in logged() and SECRET not in logged()


@pytest.mark.parametrize("url", ["https://example.com:8080/you/m@2.git", "https://[::1]/you/m@2.git"])
def test_an_at_sign_in_a_path_is_no_sign_in(url: str, logged: Logged) -> None:
    SubprocessRunner().run(python("pass", url))
    assert url in logged()


def stopped(code: str, *args: str, ready: Path) -> None:
    """Run it until it takes too long, which has to be after it is ready: it makes that file. On a slow machine it gets
    more time for that."""
    for seconds in (1, 5, 25):
        with pytest.raises(CommandFailed, match=rf"no answer after {seconds} s\)$"):
            SubprocessRunner().run(python(code, str(ready), *args), timeout=seconds)
        if ready.exists():
            return
    raise AssertionError("it was never ready")


def test_a_program_that_takes_too_long_is_stopped_with_what_it_started(tmp_path: Path) -> None:
    """The one it started holds a lock on a file for as long as it runs."""
    held = tmp_path / "held"
    held.touch()
    child = "import fcntl, sys, time; f = open(sys.argv[1], 'w'); fcntl.flock(f, 2); print('on', flush=True); "
    code = (
        "import subprocess; child = subprocess.Popen([sys.executable, '-c', sys.argv[2], sys.argv[3]], stdout=-1); "
        "child.stdout.readline(); open(sys.argv[1], 'w').close(); time.sleep(60)"
    )
    stopped(code, f"{child}time.sleep(60)", str(held), ready=tmp_path / "ready")
    # It was killed, but the system can take a moment to end it. Left alone, it would run much longer than this waits
    late = time.monotonic() + 20
    with held.open() as file:
        while True:
            try:
                fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                assert time.monotonic() < late, "it still runs"
                time.sleep(0.05)


def test_a_program_that_is_stopped_can_clean_up_first(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(runner, "STOP_SECONDS", 30)  # it is done much sooner, but not on every machine within 2
    code = (
        "import signal; signal.signal(signal.SIGTERM, lambda *_: (open(sys.argv[2], 'w').close(), sys.exit())); "
        "open(sys.argv[1], 'w').close(); time.sleep(60)"
    )
    stopped(code, str(tmp_path / "cleaned"), ready=tmp_path / "ready")
    assert (tmp_path / "cleaned").exists()


def test_what_a_program_with_the_terminal_prints_isnt_in_kitrolls_output(
    capfd: pytest.CaptureFixture[str], logged: Logged
) -> None:
    """kitroll's output can go to a file or another program, and an editor has to be seen anyway."""
    code = "print('drawn'); sys.exit(3)"
    assert SubprocessRunner().hand_over([*python(code), Hidden(SECRET)]) == 3
    assert capfd.readouterr() == ("", "drawn\n")
    assert "***: exit 3 after" in logged() and SECRET not in logged()


def test_ctrl_c_is_for_the_program_that_has_the_terminal(waits: Path) -> None:
    """And so is the signal that the connection dropped: kitroll goes on, and takes away what it left."""
    before = [signal.getsignal(each) for each in (signal.SIGINT, signal.SIGHUP)]
    code = (
        "import signal\n"
        "while not os.path.exists(sys.argv[1]) and os.getppid() != 1: time.sleep(0.05)\n"  # until kitroll waits
        "os.kill(os.getppid(), signal.SIGINT); os.kill(os.getppid(), signal.SIGHUP); "
        "sys.exit(signal.getsignal(signal.SIGHUP) != signal.SIG_DFL)"
    )
    assert SubprocessRunner().hand_over(python(code, str(waits))) == 0
    assert [signal.getsignal(each) for each in (signal.SIGINT, signal.SIGHUP)] == before


def test_a_program_with_a_time_limit_has_no_terminal_to_ask_on() -> None:
    session = python("print(os.getsid(0) == os.getpid())")
    assert SubprocessRunner().run(session, timeout=30).stdout == b"True\n"
    assert SubprocessRunner().run(session).stdout == b"False\n"
