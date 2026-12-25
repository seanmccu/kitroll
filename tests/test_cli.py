"""The command line: the options every command takes, what is printed on which stream, the exit codes and the log."""

import contextlib
import errno
import io
import json
import logging
import os
import pty
import re
import runpy
import signal
import subprocess
import sys
from collections.abc import Callable
from importlib.metadata import version
from pathlib import Path

import pytest
from macs import URL, GitHub, Machine
from terminal import Terminal

from kitroll import __version__, cli, progress, waiting
from kitroll.asking import Asker
from kitroll.cli import main
from kitroll.errors import KitrollError
from kitroll.home import Home
from kitroll.lock import hold
from kitroll.log import KEEP, LOGGER
from kitroll.progress import Progress
from kitroll.report import Report
from kitroll.runner import Hidden, SubprocessRunner

SECRET = "made-up-5ecret"

Capture = pytest.CaptureFixture[str]


def write_config(home: Home, text: str) -> Path:
    home.root.mkdir(exist_ok=True)
    home.config.write_text(text, encoding="utf-8")
    return home.config


def logs(home: Home) -> list[Path]:
    return sorted(home.logs.glob("*.log"))


def log_text(home: Home) -> str:
    return "".join(path.read_text(encoding="utf-8") for path in logs(home))


def doing(monkeypatch: pytest.MonkeyPatch, work: Callable[[Report], object]) -> None:
    """kitroll config does work instead."""
    monkeypatch.setattr(cli, "run", lambda args, home, settings, report, progress, asker: work(report))


def at_a_terminal(monkeypatch: pytest.MonkeyPatch, typed: str = "") -> Terminal:
    """The user is at a terminal, and types this. Returns the terminal that standard error goes to."""
    screen = Terminal()
    monkeypatch.setattr(sys, "stdin", Terminal(typed))
    monkeypatch.setattr(sys, "stderr", screen)
    return screen


def everything(report: Report) -> None:
    """Every kind of line a report has."""
    report.heading("To save")
    report.item("setting com.apple.dock tilesize", "64 -> 45")
    report.item("cask betterdisplay")
    report.ok("file .zprofile", "saved")
    report.warn("file .gitconfig isn't saved")
    if not report.failed:
        report.fail("mas CotEditor", "nobody is signed in")


def test_the_version_is_the_installed_packages() -> None:
    assert __version__ == version("kitroll")


@pytest.mark.parametrize("argv", [["--version"], ["config", "--version"]])
def test_version_prints_the_name_and_version(argv: list[str], capsys: Capture) -> None:
    with pytest.raises(SystemExit) as stop:
        main(argv)
    assert stop.value.code == 0
    assert capsys.readouterr().out == f"kitroll {__version__}\n"


@pytest.mark.parametrize(
    ("argv", "start", "says"),
    [
        (["--help"], "usage: kitroll [", "how a Mac is set up"),
        (["config", "--help"], "usage: kitroll config", "Changes nothing."),
    ],
)
def test_help_says_what_it_is_for(argv: list[str], start: str, says: str, capsys: Capture) -> None:
    with pytest.raises(SystemExit) as stop:
        main(argv)
    assert stop.value.code == 0
    out = capsys.readouterr().out
    assert out.startswith(start) and says in out
    assert all(option in out for option in ("--config FILE", "--quiet", "--verbose", "--version", "--help"))


def test_no_arguments_prints_the_help(home: Home, capsys: Capture) -> None:
    assert main([]) == 0
    assert capsys.readouterr().out.startswith("usage: kitroll")
    assert not home.root.exists()


@pytest.mark.parametrize(
    "argv",
    [
        ["--vers"],
        ["config", "--js"],
        ["--conf", "x", "config"],
        ["capture"],
        ["--no"],
        ["join", "https://example.com/m.git", "--copy", "desktop", "--as-is"],
        ["compare", "--take", "cask viewer"],  # from which Mac?
        # Only save and apply can approve commands
        ["init", "https://example.com/m.git", "--approve-commands"],
        ["join", "https://example.com/m.git", "--approve-commands"],
        ["compare", "desktop", "--approve-commands"],
        ["status", "--approve-commands"],
    ],
)
def test_what_kitroll_doesnt_know_is_wrong_usage(argv: list[str], capsys: Capture) -> None:
    with pytest.raises(SystemExit) as stop:
        main(argv)
    assert stop.value.code == 2
    out, err = capsys.readouterr()
    assert out == "" and "error: " in err


def test_it_runs_as_a_module(monkeypatch: pytest.MonkeyPatch, capsys: Capture) -> None:
    monkeypatch.setattr(sys, "argv", ["kitroll"])
    with pytest.raises(SystemExit) as stop:
        runpy.run_module("kitroll", run_name="__main__")
    assert stop.value.code == 0
    assert capsys.readouterr().out.startswith("usage: kitroll")


def test_config_shows_each_value_and_where_it_came_from(
    home: Home, monkeypatch: pytest.MonkeyPatch, capsys: Capture
) -> None:
    path = write_config(home, '[repo]\nurl = "git@example.com:you/my-macs.git"\n')
    monkeypatch.setenv("KITROLL_MACHINE_NAME", "desktop")
    assert main(["config"]) == 0
    assert capsys.readouterr() == (
        f"Settings file: {path}\n"
        "\n"
        "repo.url      git@example.com:you/my-macs.git  file\n"
        "machine.name  desktop                          KITROLL_MACHINE_NAME\n",
        "",
    )


def test_config_without_a_settings_file_says_where_it_looked(home: Home, capsys: Capture) -> None:
    assert main(["config"]) == 0
    assert capsys.readouterr().out == (
        f"Settings file: none ({home.config} doesn't exist)\n"
        "\n"
        "repo.url      (none)  default\n"
        "machine.name  (none)  default\n"
    )


def test_config_json_is_one_object_that_quiet_doesnt_hide(home: Home, capsys: Capture) -> None:
    path = write_config(home, '[machine]\nname = "café"\n')
    for argv in (["config", "--json"], ["--quiet", "config", "--json"]):
        assert main(argv) == 0
        out, err = capsys.readouterr()
        assert err == "" and out.isascii()  # so it is UTF-8 whatever the terminal or pipe uses
        assert json.loads(out) == {
            "file": str(path),
            "settings": [
                {"key": "repo.url", "value": None, "source": "default"},
                {"key": "machine.name", "value": "café", "source": "file"},
            ],
        }
    assert main(["config", "--quiet"]) == 0
    assert capsys.readouterr() == ("", "")


def test_the_options_work_before_and_after_the_command(tmp_path: Path, capsys: Capture) -> None:
    other = tmp_path / "other.toml"
    other.write_text("", encoding="utf-8")
    options = ["--config", str(other), "--verbose"]
    for argv in ([*options, "config", "--json"], ["config", "--json", *options]):
        assert main(argv) == 0
        out, err = capsys.readouterr()
        assert json.loads(out)["file"] == str(other) and " INFO exit 0\n" in err


def test_a_report_goes_to_standard_output(monkeypatch: pytest.MonkeyPatch, capsys: Capture) -> None:
    doing(monkeypatch, everything)
    assert main(["config"]) == 1
    out, err = capsys.readouterr()
    assert out == (
        "==> To save\n"
        "    setting com.apple.dock tilesize: 64 -> 45\n"
        "    cask betterdisplay\n"
        "    ok file .zprofile: saved\n"
        "    !! file .gitconfig isn't saved\n"
        "    FAIL mas CotEditor: nobody is signed in\n"
    )
    assert err.startswith("kitroll: the log is ") and err.count("\n") == 1


def test_quiet_prints_only_what_is_worth_knowing_and_what_failed(
    monkeypatch: pytest.MonkeyPatch, capsys: Capture
) -> None:
    doing(monkeypatch, everything)
    assert main(["config", "--quiet"]) == 1
    assert capsys.readouterr().out == (
        "    !! file .gitconfig isn't saved\n    FAIL mas CotEditor: nobody is signed in\n"
    )


def test_a_report_without_a_fail_passes(home: Home, monkeypatch: pytest.MonkeyPatch, capsys: Capture) -> None:
    doing(monkeypatch, lambda report: report.warn("file .gitconfig isn't saved"))
    assert main(["config"]) == 0
    assert capsys.readouterr().err == ""  # only a run that failed names its log
    assert log_text(home).endswith(" INFO exit 0\n")


def test_every_problem_is_an_error_on_standard_error(home: Home, capsys: Capture) -> None:
    path = write_config(home, '[repo]\nurl = 1\nulr = "x"\n')
    assert main(["config", "--json"]) == 1
    (log,) = logs(home)
    assert capsys.readouterr() == (
        "",
        f"kitroll: error: {path}: repo.ulr isn't a setting kitroll knows\n"
        f"kitroll: error: {path}: repo.url must be text, in quotes\n"
        f"kitroll: the log is {log}\n",
    )


@pytest.mark.parametrize("error", [KitrollError("do this instead"), OSError("do this instead")])
def test_an_error_on_purpose_has_no_traceback(
    error: Exception, home: Home, monkeypatch: pytest.MonkeyPatch, capsys: Capture
) -> None:
    def refuse(_: Report) -> None:
        raise error

    doing(monkeypatch, refuse)
    assert main(["config"]) == 1
    assert capsys.readouterr().err.startswith("kitroll: error: do this instead\nkitroll: the log is ")
    assert " INFO kitroll: error: do this instead\n" in log_text(home) and "Traceback" not in log_text(home)


def test_ctrl_c_stops_without_a_traceback(home: Home, monkeypatch: pytest.MonkeyPatch, capsys: Capture) -> None:
    def stop(_: Report) -> None:
        raise KeyboardInterrupt

    doing(monkeypatch, stop)
    assert main(["config"]) == 130
    assert capsys.readouterr() == ("", "kitroll: stopped\n")
    assert " INFO kitroll: stopped\n" in log_text(home) and log_text(home).endswith(" INFO exit 130\n")


def test_ctrl_c_says_what_is_left_to_do(monkeypatch: pytest.MonkeyPatch, capsys: Capture) -> None:
    def stop(_: Report) -> None:
        raise KeyboardInterrupt("open Viewer yourself")

    doing(monkeypatch, stop)
    assert main(["config"]) == 130
    assert capsys.readouterr() == ("", "kitroll: stopped: open Viewer yourself\n")


def test_a_log_has_the_command_each_program_and_what_was_printed(
    home: Home, monkeypatch: pytest.MonkeyPatch, capsys: Capture
) -> None:
    def work(report: Report) -> None:
        SubprocessRunner().run([sys.executable, "--version"])
        report.ok("file .zprofile", "saved")

    doing(monkeypatch, work)
    assert main(["config"]) == 0
    (path,) = logs(home)
    start, program, printed, end = path.read_text(encoding="utf-8").splitlines()
    assert f" INFO kitroll {__version__}, Python 3." in start and start.endswith(": kitroll config")
    assert f" DEBUG ran {sys.executable} --version: exit 0 after " in program
    assert printed.endswith(" INFO     ok file .zprofile: ***") and end.endswith(" INFO exit 0")
    assert path.name.split("-")[2] == "config" and home.logs.stat().st_mode & 0o777 == 0o700
    assert [type(handler) for handler in LOGGER.handlers] == [logging.NullHandler]  # closed


def test_verbose_or_the_variable_shows_the_log_as_it_happens(monkeypatch: pytest.MonkeyPatch, capsys: Capture) -> None:
    def work(report: Report) -> None:
        SubprocessRunner().run([sys.executable, "--version"])
        report.ok("done")

    doing(monkeypatch, work)
    assert main(["config", "--verbose"]) == 0
    by_option = capsys.readouterr()
    monkeypatch.setenv("KITROLL_DEBUG", "1")
    assert main(["config"]) == 0
    for out, err in (by_option, capsys.readouterr()):
        assert out == "    ok done\n"
        assert " DEBUG ran " in err and " INFO exit 0\n" in err and "ok done" not in err  # printed already
    monkeypatch.setenv("KITROLL_DEBUG", "0")
    assert main(["config"]) == 0
    assert capsys.readouterr().err == ""


def test_only_the_newest_logs_of_each_command_are_kept(home: Home) -> None:
    home.logs.mkdir(parents=True)
    old = [home.logs / f"20260101-{number:06}-config-1.log" for number in range(KEEP + 5)]
    others = [home.logs / name for name in ("20250101-000000-save-1.log", "mine.log")]
    for path in (*old, *others):
        path.touch()
    assert main(["config"]) == 0
    kept = [path for path in logs(home) if path not in others]
    assert len(kept) == KEEP and kept[:-1] == old[-(KEEP - 1) :]
    assert all(path.exists() for path in others)


def unexpected(_: Report) -> None:
    try:
        int(SECRET)
    except ValueError as e:
        raise KeyError(SECRET) from e


def test_an_error_nobody_expected_says_where_in_the_log_and_what_on_the_screen(
    home: Home, monkeypatch: pytest.MonkeyPatch, capsys: Capture
) -> None:
    doing(monkeypatch, unexpected)
    assert main(["config"]) == 1
    out, err = capsys.readouterr()
    assert (out, err) == ("", f"kitroll: error: KeyError: '{SECRET}'\nkitroll: the log is {logs(home)[0]}\n")
    text = log_text(home)
    assert " ERROR an error nobody expected\n" in text and " INFO kitroll: error: KeyError\n" in text
    assert text.count("in unexpected\n") == 2 and "\nwhich came from:\n" in text and "\nValueError\n" in text
    assert SECRET not in text


def test_kitroll_works_without_a_log_when_it_cant_be_written(
    home: Home, monkeypatch: pytest.MonkeyPatch, capsys: Capture
) -> None:
    home.root.mkdir()
    home.logs.write_text("a file, not a folder", encoding="utf-8")
    assert main(["config"]) == 0
    out, err = capsys.readouterr()
    assert out and err.startswith("kitroll: warning: can't write a log to ") and err.count("\n") == 1
    doing(monkeypatch, unexpected)
    assert main(["config"]) == 1
    err = capsys.readouterr().err  # nowhere else for the traceback
    assert err.count("Traceback (most recent call last)") == 2 and "the log is" not in err


@pytest.mark.parametrize(
    "code",
    ["pass", "sys.exit(3)", "time.sleep(30)"],
    ids=["says what kitroll can't read", "fails", "takes too long"],
)
def test_no_secret_is_in_the_log(code: str, home: Home, monkeypatch: pytest.MonkeyPatch, capsys: Capture) -> None:
    """A made-up one, through every way that kitroll hands on or gets something private."""
    secret = SECRET.encode()
    timeout = 1 if "sleep" in code else None
    printing = "import os, sys, time; print(sys.argv[1], sys.stdin.read(), os.environ['MADE_UP'], file=sys.stderr);"

    def work(report: Report) -> None:
        report.item("setting com.example.viewer key", f"1 -> {SECRET}")
        args = [sys.executable, "-c", f"{printing} print(sys.argv[1], flush=True); {code}", Hidden(SECRET)]
        done = SubprocessRunner().run(args, input=secret, env={"MADE_UP": SECRET}, timeout=timeout)
        assert secret in done.stdout and done.stderr.count(SECRET) == 3
        int(done.stdout)

    monkeypatch.setenv("KITROLL_MACHINE_NAME", SECRET)
    for argv in (["config"], ["config", "--json"]):
        assert main(argv) == 0
        assert SECRET in capsys.readouterr().out  # shown, and not logged
    doing(monkeypatch, work)
    trace = io.StringIO()
    monkeypatch.setattr(sys, "stderr", trace)
    assert main(["config", "--verbose"]) == 1
    assert f"1 -> {SECRET}\n" in capsys.readouterr().out
    text = log_text(home)
    assert "setting com.example.viewer key: ***\n" in text and " ***: " in text and "kitroll: error: " in text
    assert SECRET not in text
    # The trace has the log's lines, and the messages, which can end with what the log may not have
    assert SECRET not in "".join(line for line in trace.getvalue().splitlines() if line.startswith("20"))


def working(monkeypatch: pytest.MonkeyPatch, work: Callable[[Report, Progress], object]) -> None:
    """kitroll config does work instead, and shows what it does from the start."""
    monkeypatch.setattr(progress, "DELAY_SECONDS", 0)
    monkeypatch.setattr(cli, "run", lambda args, home, settings, report, progress, asker: work(report, progress))


def test_what_is_printed_never_mixes_with_the_progress(monkeypatch: pytest.MonkeyPatch) -> None:
    def work(report: Report, progress: Progress) -> None:
        with progress.show("looking at this Mac"):
            report.ok("a line")
            progress.step("a second step")
            cli._show(progress, "a table")
            progress.step("a third step")
            cli._message(progress, "a message")
            progress.step("a last step")
            assert re.fullmatch(
                r"    ok a line\na table\nkitroll: a message\nkitroll: a last step\.\.\. \d+s", screen.screen()
            )

    screen = at_a_terminal(monkeypatch)
    monkeypatch.setattr(sys, "stdout", screen)
    working(monkeypatch, work)
    assert main(["config"]) == 0
    assert screen.steps() == ["looking at this Mac", "a second step", "a third step", "a last step"]
    assert screen.screen() == "    ok a line\na table\nkitroll: a message"


def nothing(_: Report, progress: Progress) -> None:
    with progress.show("looking at this Mac"):
        pass


@pytest.mark.parametrize("option", ["--quiet", "--verbose", "--json", "KITROLL_DEBUG"])
def test_some_options_turn_the_progress_off(option: str, monkeypatch: pytest.MonkeyPatch) -> None:
    screen = at_a_terminal(monkeypatch)
    working(monkeypatch, nothing)
    if option == "KITROLL_DEBUG":
        monkeypatch.setenv(option, "1")
    assert main(["config", *([option] if option.startswith("--") else [])]) == 0
    assert screen.steps() == []


def test_the_progress_is_only_for_a_terminal(monkeypatch: pytest.MonkeyPatch, capsys: Capture) -> None:
    working(monkeypatch, nothing)
    assert main(["config"]) == 0
    assert capsys.readouterr() == ("", "")
    monkeypatch.setattr(sys, "stderr", None)  # closed before kitroll started
    assert main(["config"]) == 0
    assert capsys.readouterr() == ("", "")


def asking(monkeypatch: pytest.MonkeyPatch) -> list[object]:
    """kitroll config asks two questions instead. Returns the list that gets the answers."""
    answers: list[object] = []

    def ask(asker: Asker) -> None:
        answers.append(asker.text("What is this Mac called?", "desktop", "--name"))
        answers.append(asker.yes("Save this?", "--yes"))

    monkeypatch.setattr(cli, "run", lambda args, home, settings, report, progress, asker: ask(asker))
    return answers


def test_a_question_goes_to_standard_error_and_only_the_question_is_logged(
    home: Home, monkeypatch: pytest.MonkeyPatch, capsys: Capture
) -> None:
    answers = asking(monkeypatch)
    screen = at_a_terminal(monkeypatch, f"{SECRET}\ny\n")
    assert main(["config"]) == 0
    assert answers == [SECRET, True]
    assert screen.getvalue() == "What is this Mac called? [desktop] Save this? [y/N] "
    assert capsys.readouterr().out == ""
    text = log_text(home)
    assert " INFO asked: What is this Mac called?\n" in text and " INFO asked: Save this?\n" in text
    assert SECRET not in text


def test_verbose_asks_too_and_shows_a_question_once(monkeypatch: pytest.MonkeyPatch) -> None:
    answers = asking(monkeypatch)
    screen = at_a_terminal(monkeypatch, "\n\n")
    assert main(["config", "--verbose"]) == 0
    assert answers == ["desktop", False]
    assert screen.getvalue().count("What is this Mac called?") == 1


@pytest.mark.parametrize("why", ["--quiet", "stdin", "stderr", "Ctrl+D"])
def test_a_question_without_an_answer_fails(
    why: str, home: Home, monkeypatch: pytest.MonkeyPatch, capsys: Capture
) -> None:
    """Because of --quiet, because standard input or standard error isn't a terminal, or because the user ends it."""
    answers = asking(monkeypatch)
    screen: io.StringIO = at_a_terminal(monkeypatch, "" if why == "Ctrl+D" else "laptop\ny\n")
    if why == "stdin":
        monkeypatch.setattr(sys, "stdin", io.StringIO("laptop\ny\n"))
    elif why == "stderr":
        screen = io.StringIO()
        monkeypatch.setattr(sys, "stderr", screen)
    assert main(["config", *(["--quiet"] if why == "--quiet" else [])]) == 1
    assert answers == [] and capsys.readouterr().out == ""
    assert screen.getvalue() == (
        ("What is this Mac called? [desktop] \n" if why == "Ctrl+D" else "")
        + 'kitroll: error: nothing was changed: "What is this Mac called?" needs an answer. '
        "Give it at a terminal and without --quiet, or with --name\n"
        f"kitroll: the log is {logs(home)[0]}\n"
    )


# kitroll in a process of its own, whose standard streams are a terminal. Everything that would change this Mac is a
# stand-in, as in macs.py
AT_ITS_OWN_TERMINAL = """
import fcntl, pathlib, sys, termios
import apples, macs, pytest
from kitroll import apps, cli, preferences

fcntl.ioctl(0, termios.TIOCSCTTY, 0)  # so that it gets a SIGHUP when the terminal goes away
home, patch = pathlib.Path.home(), pytest.MonkeyPatch()
apples.install(home / ".apple", patch)
patch.setattr(cli, "SubprocessRunner", macs.Programs)
patch.setattr(cli, "why_not_private", lambda url: None)
patch.setattr(apps, "APPLICATIONS", home / "Applications")
patch.setattr(preferences, "HOME", home)
sys.exit(cli.main(sys.argv[1:]))
"""


@pytest.fixture
def changed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Capture) -> Machine:
    """A Mac with a config file that isn't as it was saved any more."""
    mac = Machine(GitHub(tmp_path, monkeypatch), "desktop")
    assert mac.run("init", URL, "--name", "desktop", "--yes") == 0
    mac.write(".zprofile", "saved\n")
    mac.keep(".zprofile")
    assert mac.run("save", "--yes") == 0
    mac.write(".zprofile", "changed\n")
    capsys.readouterr()
    return mac


def at_its_own_terminal(*argv: str) -> tuple[subprocess.Popen[bytes], int]:
    """Start kitroll at a new terminal. Returns the other end of that too."""
    ours, its = pty.openpty()
    env = os.environ | {"PYTHONPATH": str(Path(__file__).parent)}
    command = [sys.executable, "-c", AT_ITS_OWN_TERMINAL, *argv]
    process = subprocess.Popen(command, stdin=its, stdout=its, stderr=its, env=env, start_new_session=True)
    os.close(its)
    return process, ours


def read_until(terminal: int, text: str) -> None:
    """Wait until the terminal shows this. If it never does, reading fails once kitroll has ended."""
    shown = b""
    while text.encode() not in shown:
        shown += os.read(terminal, 1000)


@pytest.mark.parametrize(("argv", "text"), [(["apply", "--yes"], "saved\n"), (["apply"], "changed\n")])
def test_a_dropped_connection_doesnt_stop_an_apply(argv: list[str], text: str, changed: Machine) -> None:
    """It goes away while kitroll waits for another one to finish, so before anything is applied. Without --yes, nobody
    is there to say yes, and nothing may change."""
    with hold(changed.home.lock):
        process, terminal = at_its_own_terminal(*argv)
        read_until(terminal, "another kitroll is running")
        os.close(terminal)
    process.wait(60)
    assert (changed.user / ".zprofile").read_text(encoding="utf-8") == text
    log = max(changed.home.logs.glob("*-apply-*.log")).read_text(encoding="utf-8")
    if "--yes" in argv:
        assert waiting.read(changed.home.waiting) == {}
        assert " INFO     ok file .zprofile\n" in log and log.endswith(" INFO exit 0\n")
    else:
        assert log.endswith(" INFO exit 1\n")


def test_ctrl_c_at_a_terminal_stops_an_apply(changed: Machine) -> None:
    with hold(changed.home.lock):
        process, terminal = at_its_own_terminal("apply", "--yes")
        read_until(terminal, "another kitroll is running")
        os.write(terminal, b"\x03")
        read_until(terminal, "kitroll: stopped\r\n")
        # A Mac lets a program end only once somebody has read what it wrote to the terminal
        with contextlib.suppress(OSError):
            while os.read(terminal, 1000):
                pass
        assert process.wait(60) == 130
    os.close(terminal)
    assert (changed.user / ".zprofile").read_text(encoding="utf-8") == "changed\n"


def test_a_program_that_kitroll_runs_goes_on_too(monkeypatch: pytest.MonkeyPatch) -> None:
    said: list[bytes] = []
    ask = [sys.executable, "-c", "import signal; print(signal.getsignal(signal.SIGHUP) is signal.SIG_IGN)"]
    doing(monkeypatch, lambda _: said.append(SubprocessRunner().run(ask).stdout))
    before = signal.signal(signal.SIGHUP, signal.SIG_DFL)
    try:
        assert main(["config"]) == 0
        assert said == [b"True\n"] and signal.getsignal(signal.SIGHUP) == signal.SIG_DFL
    finally:
        signal.signal(signal.SIGHUP, before)


def test_output_that_nobody_reads_any_more_is_no_error(
    home: Home, monkeypatch: pytest.MonkeyPatch, capfd: Capture
) -> None:
    """As in kitroll status | head -1. A disk that is full is one: somebody wants to read that file."""
    reading, writing = os.pipe()
    os.close(reading)
    doing(monkeypatch, everything)
    with os.fdopen(writing, "w") as nobody:
        monkeypatch.setattr(sys, "stdout", nobody)
        assert main(["config", "--quiet"]) == 1
        nobody.flush()  # as Python does at the end
    assert capfd.readouterr().err.startswith("kitroll: the log is ") and "FAIL mas CotEditor" in log_text(home)
    doing(monkeypatch, everything)
    monkeypatch.setattr(sys, "stdout", FullDisk())
    assert main(["config"]) == 1
    assert "No space left on device" in capfd.readouterr().err


class FullDisk(io.StringIO):
    def write(self, _: str) -> int:
        raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))
