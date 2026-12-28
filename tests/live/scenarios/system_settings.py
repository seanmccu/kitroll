"""kitroll save puts the settings that need an administrator in the checklist, but for those that macOS set by itself.
kitroll apply leaves them to a person where this Mac differs, without setting them.

This is also that person, with sudo. Remote Login is only read, and compared with whether this Mac answers. What it
changes, it puts back."""

import json
import re
import socket
import subprocess
import tomllib
from dataclasses import dataclass

from machines import MAC, Results, World

FIREWALL = "/usr/libexec/ApplicationFirewall/socketfilterfw"
SCREEN_SHARING = "com.apple.screensharing"
# What the image of CI's VM sets on purpose: nothing of it ever sleeps, and there is a way in
IMAGE = {"power_ac_disksleep", "power_ac_displaysleep", "power_ac_sleep", "remote_login"}


@dataclass(frozen=True)
class Settings:
    """What this changes on the Mac."""

    display_minutes: int
    firewall: bool
    screen_sharing: bool

    @property
    def saved(self) -> dict[str, object]:
        return {
            "firewall": self.firewall,
            "power_ac_displaysleep": self.display_minutes,
            "screen_sharing": self.screen_sharing,
        }


WANTED = Settings(137, firewall=True, screen_sharing=True)
OTHER = Settings(149, firewall=False, screen_sharing=False)
DEFAULT = Settings(10, firewall=False, screen_sharing=False)


def run(world: World, results: Results) -> None:
    before = look()
    world.kitroll("add", world.url, "--name", MAC, "--no-confirm")
    by_itself = checklist(world).keys() - IMAGE
    # If this fails after an update, macOS has another default: it goes in the table in system_settings.py
    results.check("a save has nothing that macOS set by itself", not by_itself, str(sorted(by_itself)))
    try:
        check(world, results)
    finally:
        set_all(before)


def check(world: World, results: Results) -> None:
    set_all(WANTED)
    world.kitroll("save", "--no-confirm")
    saved = checklist(world)
    results.check("a save puts them in the checklist", WANTED.saved.items() <= saved.items(), str(saved))
    results.check("Remote Login is what this Mac answers", saved.get("remote_login", False) == answers(22), str(saved))

    set_all(OTHER)
    names = {f"system {name}" for name in WANTED.saved}
    changed = {change["name"] for change in world.status()["to_save"]}
    results.check("status sees what changed", changed == names, str(changed))
    world.kitroll("apply", "--no-confirm")
    results.check("an apply sets none of them", look() == OTHER, str(look()))
    status = world.status()
    waits = {item["name"] for item in status["waiting"] if item["why"]}
    results.check("they wait for a person, each with a step", waits == names, str(status))
    shown = json.dumps(status)
    values = {str(WANTED.display_minutes), str(OTHER.display_minutes)}
    results.check("status --json has no value", not any(value in shown for value in values), shown)
    world.kitroll("save", "--no-confirm")
    results.check("a save leaves them in the checklist", checklist(world) == saved)

    commits = world.commits()
    set_all(WANTED)
    world.kitroll("save", "--no-confirm")
    world.kitroll("apply", "--no-confirm")
    status = world.status()
    nothing = not status["to_save"] and not status["waiting"] and world.commits() == commits
    results.check("once a person has set them, a save and an apply find nothing to do", nothing, str(status))

    sudo(FIREWALL, "--setblockall", "on")
    changed = {change["name"] for change in world.status()["to_save"]}
    sudo(FIREWALL, "--setblockall", "off")
    results.check(
        "a firewall that blocks everything is another setting", changed == {"system firewall_block_all"}, str(changed)
    )

    set_all(DEFAULT)
    world.kitroll("save", "--no-confirm")
    left = checklist(world).keys() & WANTED.saved.keys()
    results.check("what is back at its default leaves the checklist", not left, str(sorted(left)))


def checklist(world: World) -> dict[str, object]:
    found: dict[str, object] = tomllib.loads(world.saved("checklist.toml")).get("system", {})
    return found


def look() -> Settings:
    minutes = re.search(r"^AC Power:\n(?: .*\n)*? displaysleep +(\d+)$", said("pmset", "-g", "custom"), re.MULTILINE)
    assert minutes, "pmset doesn't say when the display turns off"
    return Settings(
        int(minutes[1]),
        firewall="State = 0" not in said(FIREWALL, "--getglobalstate"),
        screen_sharing=f'"{SCREEN_SHARING}" => enabled' in said("launchctl", "print-disabled", "system"),
    )


def set_all(settings: Settings) -> None:
    sudo("pmset", "-c", "displaysleep", str(settings.display_minutes))
    sudo(FIREWALL, "--setglobalstate", "on" if settings.firewall else "off")
    # What System Settings writes down too. This doesn't start or stop the service
    sudo("launchctl", "enable" if settings.screen_sharing else "disable", f"system/{SCREEN_SHARING}")


def answers(port: int) -> bool:
    try:
        socket.create_connection(("127.0.0.1", port), timeout=5).close()
    except OSError:
        return False
    return True


def said(*command: str) -> str:
    return subprocess.run(command, capture_output=True, text=True, check=True).stdout


def sudo(*command: str) -> None:
    subprocess.run(["sudo", "-n", *command], capture_output=True, check=True)
