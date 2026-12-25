"""The apps that run on this Mac. kitroll never quits or starts one."""

import json
from pathlib import Path

from kitroll.errors import KitrollError
from kitroll.runner import Runner

LIST = """
ObjC.import("AppKit");
function run() {
  const apps = $.NSWorkspace.sharedWorkspace.runningApplications.js;
  return JSON.stringify(apps.filter(app => !app.bundleIdentifier.isNil() && !app.bundleURL.isNil()).map(app =>
    [app.bundleIdentifier.js, app.bundleURL.path.js]));
}
"""


def running(runner: Runner) -> dict[str, str]:
    """The apps that run in the user's session, by identifier, each with its name. Also those without a window or a
    place in the Dock."""
    try:  # with the script as input, since the log has every argument
        done = runner.run(["osascript", "-l", "JavaScript", "-"], input=LIST.encode(), timeout=30)
    except KitrollError as e:
        raise KitrollError(f"kitroll can't tell which apps are running: {e}", unlogged=e.unlogged) from None
    return {identifier: Path(path).stem for identifier, path in json.loads(done.stdout)}
