"""kitroll checklist has the steps that only a person can do on this Mac, and opens the page of an app or the pane of a
setting after Return, and nothing before. It opens no address that isn't a web page, and changes nothing.

The page is on a small web server here, which sees that a browser asks for it. Which pane System Settings shows isn't
checked: nothing says so but the screen."""

import json
import re
import shutil
import subprocess
import threading
import time
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from machines import MAC, Results, World

from scenarios.apps_by_hand import IDENTIFIER, MADE_UP, make_up
from scenarios.system_settings import OTHER, WANTED, look, set_all

OWN = ("Enter the made-up-license", "Clone your made-up-repos")
SETTINGS, OTHER_APP = "/System/Applications/System Settings.app", "/System/Applications/Calculator.app"
OPENS_SECONDS = 90  # how long a browser may take that was never started on this Mac
NOTHING_SECONDS = 10  # how long to wait for something that shouldn't open


class Page:
    """A web server with one page, which remembers what was asked for."""

    def __init__(self) -> None:
        asked = self.asked = list[str]()

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                asked.append(self.path)
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"a made-up page")

            def log_message(self, *_: object) -> None:
                pass

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.address = f"http://127.0.0.1:{self._server.server_port}/made-up-player"
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()


def run(world: World, results: Results) -> None:
    before, page = look(), Page()
    quit_all()
    try:
        check(world, results, page)
    finally:
        page.close()
        quit_all()
        set_all(before)
        shutil.rmtree(MADE_UP, ignore_errors=True)


def check(world: World, results: Results, page: Page) -> None:
    make_up()
    set_all(WANTED)
    world.kitroll("add-mac", world.url, "--name", MAC, "--no-confirm")
    decide(world, page.address)
    world.values |= set(OWN)  # they may be in no log
    world.kitroll("save", "--no-confirm")
    done = world.kitroll("checklist")
    results.check("on the Mac that was saved, only the user's own steps are left", steps(done) == len(OWN), done)

    shutil.rmtree(MADE_UP)
    set_all(OTHER)
    world.kitroll("apply", "--no-confirm")
    before = state(world)
    listed = world.kitroll("checklist")
    parts = [
        f"from {page.address}\n",
        "> Network > Firewall: on\n",
        "sudo pmset -c displaysleep\n",
        "Sharing: on\n",
        *OWN,
    ]
    places = [listed.find(part) for part in parts]
    in_order = -1 not in places and places == sorted(places) and steps(listed) == len(parts)
    results.check("without a terminal, it lists all of them in their order", in_order, listed)

    at_terminal(world, "n\n" * len(parts))
    time.sleep(NOTHING_SECONDS)
    opened = [*page.asked, *(app for app in (SETTINGS, OTHER_APP) if runs(app))]
    results.check("nothing opens without Return", not opened, str(opened))
    at_terminal(world, "\nq\n")
    asked = wait_for(lambda: "/made-up-player" in page.asked)
    results.check("Return opens the page of an app in the browser", asked, str(page.asked))
    results.check("and nothing else", not runs(SETTINGS))
    at_terminal(world, "n\nn\nn\n\nq\n")
    results.check("Return opens System Settings for a setting", wait_for(lambda: runs(SETTINGS)))

    decide(world, f"file://{OTHER_APP}")
    at_terminal(world, "\nq\n")
    time.sleep(NOTHING_SECONDS)
    results.check("an address that isn't a web page isn't opened", not runs(OTHER_APP))
    decide(world, page.address)
    results.check("it changed nothing", state(world) == before)


def decide(world: World, download: str) -> None:
    """Write the user's own steps and this address in kitroll.toml, in place of what is there."""
    path = world.home / f".kitroll/repo/machines/{MAC}/kitroll.toml"
    text = path.read_text(encoding="utf-8").partition("\n[app.")[0]
    text = re.sub(r"^steps = .*$", lambda _: f"steps = {json.dumps(OWN)}", text, flags=re.MULTILINE)
    path.write_text(f"{text}\n[app.{json.dumps(IDENTIFIER)}]\ndownload = {json.dumps(download)}\n", encoding="utf-8")


def at_terminal(world: World, typed: str) -> None:
    world.kitroll("checklist", typed=typed, all_on_screen=True)


def steps(shown: str) -> int:
    return shown.count("==> Step ")


def state(world: World) -> tuple[object, ...]:
    """What the checklist may not change: the settings repo, kitroll's own files but for its logs, and the settings."""
    root = world.home / ".kitroll"
    kept = [
        path for path in root.rglob("*") if path.is_file() and "logs" not in path.parts and ".git" not in path.parts
    ]
    return world.tree(), world.commits(), {path: path.read_bytes() for path in kept}, look()


def runs(app: str) -> bool:
    return subprocess.run(["pgrep", "-f", f"^{app}/Contents/MacOS/"], capture_output=True).returncode == 0


def wait_for(happened: Callable[[], bool]) -> bool:
    late = time.monotonic() + OPENS_SECONDS
    while not happened():
        if time.monotonic() > late:
            return False
        time.sleep(1)
    return True


def quit_all() -> None:
    """Quit what this opens, also if an earlier scenario left it open. The Mac is thrown away afterwards."""
    for name in ("System Settings", "Safari", "Calculator"):
        subprocess.run(["killall", name], capture_output=True)
