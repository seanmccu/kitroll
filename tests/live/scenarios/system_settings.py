"""kitroll save puts the settings that need an administrator in the checklist, and kitroll apply leaves them to a person
where this Mac differs, without setting them.

This is also that person, with sudo. Remote Login and FileVault are only read, and compared with what else says whether
they are on. What it changes, it puts back."""

import json
import re
import socket
import subprocess
import tomllib
from dataclasses import dataclass

from machines import MAC, Results, World

FIREWALL = "/usr/libexec/ApplicationFirewall/socketfilterfw"
SCREEN_SHARING = "com.apple.screensharing"


@dataclass(frozen=True)
class Settings:
    """What this changes on the Mac."""

    name: str
    display_minutes: int
    firewall: bool
    screen_sharing: bool

    @property
    def saved(self) -> dict[str, object]:
        return {
            "computer_name": self.name,
            "firewall": self.firewall,
            "power_ac_displaysleep": self.display_minutes,
            "screen_sharing": self.screen_sharing,
        }


WANTED = Settings("Kitroll Made Up Mac", 7, firewall=True, screen_sharing=True)
OTHER = Settings("Another Kitroll Made Up Mac", 9, firewall=False, screen_sharing=False)


def run(world: World, results: Results) -> None:
    before = look()
    world.values |= {WANTED.name, OTHER.name}
    try:
        check(world, results)
    finally:
        set_all(before)


def check(world: World, results: Results) -> None:
    set_all(WANTED)
    world.kitroll("init", world.url, "--name", MAC, "--yes")
    saved = checklist(world)
    results.check("a save puts them in the checklist", WANTED.saved.items() <= saved.items(), str(saved))
    results.check("Remote Login is what this Mac answers", saved.get("remote_login") == answers(22), str(saved))
    results.check("FileVault is what the disk says", saved.get("filevault") == encrypted(), str(saved))

    set_all(OTHER)
    names = {f"system {name}" for name in WANTED.saved}
    changed = {change["name"] for change in world.status()["to_save"]}
    results.check("status sees what changed", changed == names, str(changed))
    world.kitroll("apply", "--yes")
    results.check("an apply sets none of them", look() == OTHER, str(look()))
    status = world.status()
    waits = {item["name"] for item in status["waiting"] if item["why"]}
    results.check("they wait for a person, each with a step", waits == names, str(status))
    shown = json.dumps(status)
    results.check("status --json has no value", WANTED.name not in shown and OTHER.name not in shown, shown)
    world.kitroll("save", "--yes")
    results.check("a save leaves them in the checklist", checklist(world) == saved)

    commits = world.commits()
    set_all(WANTED)
    world.kitroll("save", "--yes")
    world.kitroll("apply", "--yes")
    status = world.status()
    nothing = not status["to_save"] and not status["waiting"] and world.commits() == commits
    results.check("once a person has set them, a save and an apply find nothing to do", nothing, str(status))

    sudo(FIREWALL, "--setblockall", "on")
    changed = {change["name"] for change in world.status()["to_save"]}
    sudo(FIREWALL, "--setblockall", "off")
    results.check(
        "a firewall that blocks everything is another setting", changed == {"system firewall_block_all"}, str(changed)
    )


def checklist(world: World) -> dict[str, object]:
    found: dict[str, object] = tomllib.loads(world.saved("checklist.toml")).get("system", {})
    return found


def look() -> Settings:
    minutes = re.search(r"^AC Power:\n(?: .*\n)*? displaysleep +(\d+)$", said("pmset", "-g", "custom"), re.MULTILINE)
    assert minutes, "pmset doesn't say when the display turns off"
    return Settings(
        said("scutil", "--get", "ComputerName").removesuffix("\n"),
        int(minutes[1]),
        firewall="State = 0" not in said(FIREWALL, "--getglobalstate"),
        screen_sharing=f'"{SCREEN_SHARING}" => enabled' in said("launchctl", "print-disabled", "system"),
    )


def set_all(settings: Settings) -> None:
    sudo("scutil", "--set", "ComputerName", settings.name)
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


def encrypted() -> bool:
    return re.search(r"^ *FileVault: +Yes", said("diskutil", "info", "/"), re.MULTILINE) is not None


def said(*command: str) -> str:
    return subprocess.run(command, capture_output=True, text=True, check=True).stdout


def sudo(*command: str) -> None:
    subprocess.run(["sudo", "-n", *command], capture_output=True, check=True)
