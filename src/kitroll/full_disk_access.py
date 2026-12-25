"""Full Disk Access: what an app needs, and with it all that runs in the app, to read and change what macOS protects.
macOS never asks for it. docs/full-disk-access.md says more."""

import os

from kitroll.errors import KitrollError
from kitroll.runner import Runner
from kitroll.running import running

# What macOS sets for an app and all that the app starts, such as a shell. It isn't documented
STARTED_BY = "__CFBundleIdentifier"
OVER_SSH = "SSH_CONNECTION"  # what sshd sets for all that runs in a connection


def how_to_turn_on(runner: Runner) -> str:
    """What to do to give it to what kitroll runs in."""
    if _over_ssh():
        return (
            "to turn it on for what runs over SSH, open System Settings > General > Sharing on the Mac's screen, click "
            "the (i) next to Remote Login, and turn on Allow full disk access for remote users. Then connect again"
        )
    return (
        f"to turn it on for {_app(runner)}, open System Settings > Privacy & Security > Full Disk Access. Then quit "
        "that app and open it again"
    )


def what_it_allows() -> str:
    where = "over SSH" if _over_ssh() else "in that app"
    return f"everything that runs {where} can then read your mail, messages and the like"


def _over_ssh() -> bool:
    return bool(os.environ.get(OVER_SSH))


def _app(runner: Runner) -> str:
    """The app that kitroll runs in, by its name if that can be told."""
    unknown = "the app that kitroll runs in, such as Terminal"
    try:
        return running(runner).get(os.environ.get(STARTED_BY, ""), unknown)
    except KitrollError:
        return unknown
