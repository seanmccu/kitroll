"""The kitroll command. Only this module prints; the rest of the package returns values."""

import argparse
import errno
import json
import logging
import os
import platform
import shlex
import signal
import sys
import traceback
from collections.abc import Sequence
from pathlib import Path
from typing import TextIO

from kitroll import __version__, approved, commands
from kitroll.asking import Asker
from kitroll.errors import KitrollError, SettingsError
from kitroll.home import Home, find
from kitroll.log import RunLog
from kitroll.progress import Progress
from kitroll.remote import why_not_private
from kitroll.report import Level, Line, Report
from kitroll.runner import SubprocessRunner
from kitroll.settings import Setting, Settings, Source, debug_wanted, env_name, load

# The exit code when the user stops kitroll with Ctrl+C, as shells have it
STOPPED = 130
# Why nothing can be printed any more: the terminal is gone, or the program that kitroll's output goes to
GONE = (errno.EIO, errno.EPIPE)

DESCRIPTION = (
    "Save how a Mac is set up in a private git repo of your own, and set up another Mac from it. "
    "kitroll is being rebuilt. So far it knows apps and their settings, macOS settings and config files."
)

_log = logging.getLogger(__name__)


def parser() -> argparse.ArgumentParser:
    # Without abbreviations: a script that uses --js for --json would break once another option starts with --js
    p = argparse.ArgumentParser(prog="kitroll", description=DESCRIPTION, allow_abbrev=False)
    _add_common_options(p)
    names = p.add_subparsers(title="commands", dest="command", metavar="<command>")
    init = _add_command(names, "init", "save the first Mac to a settings repo that has none yet")
    join = _add_command(names, "join", "add this Mac to a settings repo that has others, or set up one of those again")
    for p_new in (init, join):
        p_new.add_argument("url", metavar="<repo-url>", help="an HTTPS or SSH URL of a private git repo of yours")
        p_new.add_argument("--name", help="what this Mac is called: the name of its folder in the repo")
    start = join.add_mutually_exclusive_group()
    start.add_argument("--copy", metavar="MAC", help="give this Mac a new folder, with what this other one has")
    start.add_argument("--as-is", action="store_true", help="give this Mac a new folder, with what is on it now")
    save = _add_command(names, "save", "show what changed on this Mac, ask, and save it to the settings repo")
    apply = _add_command(names, "apply", "show what the settings repo would change on this Mac, ask, and do it")
    for p_yes, what in ((init, "save"), (save, "save"), (apply, "apply")):
        p_yes.add_argument("--yes", action="store_true", help=f"{what} what it lists without asking")
    for p_runs in (save, apply):
        p_runs.add_argument(
            approved.OPTION,
            action="store_true",
            help="show the commands in kitroll.toml that are new on this Mac or have changed, and run them without "
            "asking, now and from then on. --yes doesn't",
        )
    join.add_argument(
        "--yes",
        action="store_true",
        help="without asking, take over the folder of the Mac by that name, or with --copy or --as-is save all that "
        "it lists",
    )
    compare = _add_command(
        names,
        "compare",
        "show what differs between this Mac and another one in the settings repo, and take what you pick",
    )
    compare.add_argument("mac", metavar="<mac>", nargs="?", help="the other Mac. Without it, list those in the repo")
    compare.add_argument(
        "--take",
        metavar="ITEM",
        action="append",
        default=[],
        help="take this without asking: an item or a group, by its name in the list. For several, repeat the option",
    )
    status = _add_command(names, "status", "show what differs between this Mac and the settings repo. Changes nothing")
    config = _add_command(names, "config", "show the settings and where each came from. Changes nothing")
    for p_json in (status, config):
        p_json.add_argument("--json", action="store_true", help="print one JSON object, for scripts")
    return p


def _add_command(
    commands: "argparse._SubParsersAction[argparse.ArgumentParser]", name: str, about: str
) -> argparse.ArgumentParser:
    p = commands.add_parser(name, help=about, description=f"{about[0].upper()}{about[1:]}.", allow_abbrev=False)
    _add_common_options(p, suppress=True)
    return p


def _add_common_options(p: argparse.ArgumentParser, *, suppress: bool = False) -> None:
    """The options that work both before and after the command. suppress is for the ones after it: without the option
    there, what was given before the command stays."""
    p.add_argument("--version", action="version", version=f"kitroll {__version__}")
    p.add_argument(
        "--config",
        metavar="FILE",
        type=Path,
        default=argparse.SUPPRESS if suppress else None,
        help="read this settings file instead of ~/.kitroll/config.toml",
    )
    p.add_argument(
        "--quiet",
        action="store_true",
        default=argparse.SUPPRESS if suppress else False,
        help="print only problems: !! and FAIL lines, warnings and errors",
    )
    p.add_argument(
        "--verbose",
        action="store_true",
        default=argparse.SUPPRESS if suppress else False,
        help="show what kitroll does as it happens: the lines of its log, on standard error",
    )


def main(argv: Sequence[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    p = parser()
    args = p.parse_args(argv)
    if args.command is None:
        p.print_help()
        return 0
    if args.command == "compare" and args.take and args.mac is None:
        p.error("--take needs the Mac to take from: kitroll compare <mac> --take ITEM")
    home = find(os.environ)
    args.verbose = args.verbose or debug_wanted(os.environ)
    progress = _progress(args)
    # A connection to this Mac can drop, also because of what kitroll does to it. Every command then goes on to its end:
    # none is better cut off halfway, and one that has a question gets no answer to it. The programs that kitroll runs
    # inherit this
    hangup = signal.signal(signal.SIGHUP, signal.SIG_IGN)
    run_log = RunLog(home.logs, args.command, trace=sys.stderr if args.verbose else None)
    system = f"Python {platform.python_version()}, {platform.platform()}"
    _log.info(f"kitroll {__version__}, {system}: {shlex.join(['kitroll', *argv])}")
    if run_log.problem:
        _message(progress, run_log.problem, "warning")
    try:
        code = _run_command(args, home, progress)
    except KeyboardInterrupt as e:  # which can say what is left to do
        _message(progress, f"stopped: {e}" if str(e) else "stopped")
        code = STOPPED
    except Exception as e:  # a bug: the log says where, or without one the screen
        _log.exception("an error nobody expected")
        if run_log.path is None:
            with progress.hidden():
                traceback.print_exc()
        _message(progress, type(e).__name__, "error", unlogged=f": {e}")
        code = 1
    if code == 1 and run_log.path is not None:
        _message(progress, f"the log is {run_log.path}")
    _log.info(f"exit {code}")
    run_log.close()
    signal.signal(signal.SIGHUP, hangup)
    return code


def _progress(args: argparse.Namespace) -> Progress:
    """What shows that kitroll is working: nothing for a script, or with --quiet. The log's lines would mix with it, and
    say more."""
    silent = args.quiet or args.verbose or getattr(args, "json", False) or not _is_terminal(sys.stderr)
    return Progress(None if silent else sys.stderr)


def _asker(args: argparse.Namespace, progress: Progress) -> Asker:
    """What asks the user a question: nobody is there to answer one in a script, and --quiet asks none."""
    can_ask = not args.quiet and _is_terminal(sys.stdin) and _is_terminal(sys.stderr)
    return Asker(sys.stdin if can_ask else None, _question, progress)


def _is_terminal(stream: TextIO | None) -> bool:
    """A stream that was closed before kitroll started is None."""
    return stream is not None and stream.isatty()


def _run_command(args: argparse.Namespace, home: Home, progress: Progress) -> int:
    """Run a command, and say why if it can't do what was asked. Returns the exit code."""
    try:
        report = Report(lambda line: _line(progress, line, quiet=args.quiet))
        run(args, home, load(home, os.environ, args.config), report, progress, _asker(args, progress))
        return 1 if report.failed else 0
    except SettingsError as e:
        for problem in e.problems:
            _message(progress, problem, "error")
    except KitrollError as e:
        _message(progress, str(e), "error", unlogged=e.unlogged)
    except OSError as e:
        _message(progress, str(e), "error")
    return 1


def run(
    args: argparse.Namespace, home: Home, settings: Settings, report: Report, progress: Progress, asker: Asker
) -> None:
    """Do what a command is for. A line in the report that says FAIL makes it exit with 1, and so does an error."""
    if args.command == "config":
        if args.json:
            _show(progress, config_json(settings))
        elif not args.quiet:
            _show(progress, config_text(settings, home))
        return
    kitroll = commands.Kitroll(
        home=home,
        settings=settings,
        user=Path.home(),
        runner=SubprocessRunner(),
        why_not_private=why_not_private,
        report=report,
        progress=progress,
        asker=asker,
        note=lambda text: None if args.quiet else _message(progress, text),
    )
    if args.command == "init":
        commands.init(kitroll, args.url, args.name, yes=args.yes)
    elif args.command == "join":
        commands.join(kitroll, args.url, args.name, copy=args.copy, as_is=args.as_is, yes=args.yes)
    elif args.command == "save":
        commands.save(kitroll, yes=args.yes, approve=args.approve_commands)
    elif args.command == "apply":
        commands.apply(kitroll, yes=args.yes, approve=args.approve_commands)
    elif args.command == "compare":
        commands.compare_with(kitroll, args.mac, args.take)
    elif args.json:
        _show(progress, commands.status_json(kitroll))
    else:
        commands.status(kitroll)


def _line(progress: Progress, line: Line, *, quiet: bool) -> None:
    """Print a line of the report."""
    if quiet and line.level not in (Level.WARN, Level.FAIL):
        return
    with progress.hidden():
        _print(line.shown, sys.stdout)
    _printed(line.logged)


def _show(progress: Progress, text: str) -> None:
    """Print a result that isn't a report, such as a table or JSON. It can have values, so it isn't logged."""
    with progress.hidden():
        _print(text, sys.stdout)
    _printed("a result that isn't in the log")


def _message(progress: Progress, text: str, kind: str = "", *, unlogged: str = "") -> None:
    """Print a message about the run. kind is error or warning, and a note has none. unlogged is the end of it that the
    log may not have."""
    line = f"kitroll: {kind}: {text}" if kind else f"kitroll: {text}"
    with progress.hidden():
        _print(f"{line}{unlogged}", sys.stderr)
    _printed(line)


def _question(text: str) -> None:
    """Print a question, with room for the answer after it. The Asker hides the progress and logs what it asks."""
    _print(text, sys.stderr, end="")


def _print(text: str, stream: TextIO, end: str = "\n") -> None:
    """Print, if there is still somebody to print for. The log gets its line either way."""
    try:
        print(text, end=end, file=stream, flush=True)
    except OSError as e:
        if e.errno not in GONE:
            raise
        # The stream keeps what it couldn't write, and would fail with it again at the end
        nowhere = os.open(os.devnull, os.O_WRONLY)
        os.dup2(nowhere, stream.fileno())
        os.close(nowhere)


def _printed(text: str) -> None:
    """Log what was printed. The trace leaves it out, since the screen has it already."""
    _log.info(text, extra={"printed": True})


def config_json(settings: Settings) -> str:
    """What kitroll config --json prints. Its fields are part of the interface (docs/cli.md)."""
    return json.dumps(
        {
            "file": None if settings.file is None else str(settings.file),
            "settings": [{"key": s.key, "value": s.value, "source": s.source} for s in settings.all],
        },
        indent=2,
    )


def config_text(settings: Settings, home: Home) -> str:
    rows = [(s.key, s.value or "(none)", _origin(s)) for s in settings.all]
    keys, values = (max(len(row[column]) for row in rows) for column in (0, 1))
    file = settings.file or f"none ({home.config} doesn't exist)"
    return "\n".join(
        [f"Settings file: {file}", "", *(f"{key:<{keys}}  {value:<{values}}  {origin}" for key, value, origin in rows)]
    )


def _origin(setting: Setting) -> str:
    return env_name(setting.key) if setting.source is Source.ENVIRONMENT else setting.source
