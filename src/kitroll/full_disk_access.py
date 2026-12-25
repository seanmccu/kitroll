"""Full Disk Access: what an app needs, and with it all that runs in the app, to read and change what macOS protects.
macOS never asks for it. docs/full-disk-access.md says more."""

import os
from collections.abc import Sequence

from kitroll.errors import KitrollError
from kitroll.parts import Step, pane
from kitroll.runner import Runner
from kitroll.running import running
from kitroll.system_settings import SETTINGS

# What macOS sets for an app and all that the app starts, such as a shell. It isn't documented
STARTED_BY = "__CFBundleIdentifier"
OVER_SSH = "SSH_CONNECTION"  # what sshd sets for all that runs in a connection
# Where System Settings has it, from macOS 27.2.1's own files
FOR_APPS = pane("com.apple.settings.PrivacySecurity.extension?Privacy_AllFiles")
FOR_SSH = SETTINGS["remote_login"].step.opens  # one step with that, if both are left


def how_to_turn_on(runner: Runner) -> str:
    """What to do to give it to what kitroll runs in."""
    return f"to turn it on for {_needs_it(runner)}, open {_where()}"


def what_it_allows() -> str:
    return f"everything that runs {_in()} can then read your mail, messages and the like"


def steps(runner: Runner, waits: Sequence[str]) -> list[Step]:
    """The same as one step of the checklist, for what waits for it, by the names of items or groups."""
    to_get = f"to get {', '.join(waits)}"
    only_if = f"only if everything that runs {_in()} may read your mail, messages and the like"
    if _over_ssh():
        todo, place = f"turn on Full Disk Access for {_needs_it(runner)}", FOR_SSH
        abouts = (to_get, f"in {_where()}", only_if)
    else:  # in the words of the step for an app that somebody allowed it (permissions.py), since they can be one step
        todo, place = "allow Full Disk Access in System Settings > Privacy & Security", FOR_APPS
        abouts = (f"for {_needs_it(runner)}, {to_get}", only_if, "then quit that app and open it again")
    return [Step(todo, about, place) for about in abouts]


def _where() -> str:
    if _over_ssh():
        return (
            "System Settings > General > Sharing on the Mac's screen, click the (i) next to Remote Login, and turn "
            "on Allow full disk access for remote users. Then connect again"
        )
    return "System Settings > Privacy & Security > Full Disk Access. Then quit that app and open it again"


def _in() -> str:
    return "over SSH" if _over_ssh() else "in that app"


def _needs_it(runner: Runner) -> str:
    return "what runs over SSH" if _over_ssh() else _app(runner)


def _over_ssh() -> bool:
    return bool(os.environ.get(OVER_SSH))


def _app(runner: Runner) -> str:
    """The app that kitroll runs in, by its name if that can be told."""
    unknown = "the app that kitroll runs in, such as Terminal"
    try:
        return running(runner).get(os.environ.get(STARTED_BY, ""), unknown)
    except KitrollError:
        return unknown
