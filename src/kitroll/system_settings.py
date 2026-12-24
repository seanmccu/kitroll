"""The macOS settings that only an administrator can change: power, sharing, the firewall, FileVault and the Mac's name.
kitroll reads them, which needs no password, and never sets them. In a Mac's folder they are in checklist.toml, and
each has a step for a person, for a Mac that differs.

What a program prints is only taken if it looks as expected. Anything else is an error: a setting that is taken for off
would be saved as off."""

import re
from collections.abc import Iterator, Sequence
from pathlib import Path

from kitroll import files, toml_file
from kitroll.errors import KitrollError
from kitroll.parts import Item, Result
from kitroll.runner import Runner

CHECKLIST, SYSTEM = "checklist.toml", "system"  # the file, and the table in it
FIREWALL = "/usr/libexec/ApplicationFirewall/socketfilterfw"

# pmset has the settings for each source of power apart: its heading, what kitroll calls it, and pmset's option for it
SOURCES = {"AC Power:": ("ac", "-c"), "Battery Power:": ("battery", "-b"), "UPS Power:": ("ups", "-u")}
# The settings of pmset that System Settings has too, by pmset's names, and what the value is. The others, such as
# hibernatemode, depend on the model: on another Mac, each would be a step that nobody should do
POWER = {
    "autorestart": "start up after a power failure: 1 is on",
    "autorestartatconnect": "start up when power is connected: 1 is on",
    "disksleep": "minutes until hard disks sleep: 0 is never",
    "displaysleep": "minutes until the display turns off: 0 is never",
    "highpowermode": "High Power Mode: 1 is on",
    "lessbright": "dim the display a little: 1 is on",
    "lowpowermode": "Low Power Mode: 1 is on",
    "powermode": "energy mode: 0 is automatic, 1 low power, 2 high power",
    "powernap": "Power Nap: 1 is on",
    "sleep": "minutes until the Mac sleeps: 0 is never",
    "womp": "wake for network access: 1 is on",
}
# Each setting by its name in the file, with the type of its value and what a person does to set it
SETTINGS: dict[str, tuple[type, str]] = {
    "computer_name": (str, "set the Mac's name in System Settings > General > About"),
    "filevault": (bool, "set FileVault in System Settings > Privacy & Security"),
    "firewall": (bool, "set the firewall in System Settings > Network > Firewall"),
    "firewall_block_all": (
        bool,
        "set Block all incoming connections in System Settings > Network > Firewall > Options",
    ),
    "remote_login": (bool, "set Remote Login in System Settings > General > Sharing"),
    "screen_sharing": (bool, "set Screen Sharing in System Settings > General > Sharing"),
} | {
    f"power_{source}_{name}": (int, f"run sudo pmset {option} {name} with this value ({about})")
    for source, option in SOURCES.values()
    for name, about in POWER.items()
}
# The services behind two of them, as launchd calls them
SERVICES = {"remote_login": "com.openssh.sshd", "screen_sharing": "com.apple.screensharing"}


class SystemSettings:
    noun = "system setting"

    def __init__(self, runner: Runner) -> None:
        self._runner = runner

    def read(self) -> list[Item]:
        values = {
            "computer_name": _computer_name(self._ask("scutil", "--get", "ComputerName")),
            "filevault": _filevault(self._ask("fdesetup", "status")),
            **_firewall(self._ask(FIREWALL, "--getglobalstate")),
            **_power(self._ask("pmset", "-g", "custom")),
            **_services(self._ask("launchctl", "print-disabled", "system")),
        }
        return [_item(name, value) for name, value in values.items()]

    def _ask(self, *command: str) -> str:
        return self._runner.run(command).stdout.decode("utf-8", "replace")

    def apply(self, items: Sequence[Item]) -> Iterator[Result]:
        """Nothing: every item has a step, so the core gives this none."""
        return iter(())

    def load(self, folder: Path) -> list[Item]:
        checklist = folder / CHECKLIST
        values = (toml_file.read(checklist) or {}).get(SYSTEM, {})
        if not isinstance(values, dict):
            raise KitrollError(f"{checklist}: {SYSTEM} must be a table")
        for name, value in values.items():
            # type, since True is an int too
            if name not in SETTINGS or type(value) is not SETTINGS[name][0]:
                raise KitrollError(
                    f"{checklist}: {toml_file.quote_key(name)} in [{SYSTEM}] isn't a setting that kitroll knows, or "
                    "has a value of another type"
                )
        return [_item(name, value) for name, value in values.items()]

    def store(self, folder: Path, items: Sequence[Item]) -> None:
        checklist = folder / CHECKLIST
        text = checklist.read_text(encoding="utf-8") if checklist.exists() else ""
        values = {item.name.partition(" ")[2]: item.value for item in items}
        files.replace_or_remove(checklist, toml_file.with_table(text, SYSTEM, values))

    def gaps(self) -> dict[str, str]:
        return {}

    def why_unsure(self, item: Item) -> str | None:
        return None


def _item(name: str, value: object) -> Item:
    shown = ("on" if value else "off") if isinstance(value, bool) else str(value)
    return Item(f"{SYSTEM} {name}", value, shown, step=SETTINGS[name][1])


def _computer_name(printed: str) -> str:
    name = printed.removesuffix("\n")
    if not name:
        raise _unknown("scutil", printed)
    return name


def _filevault(printed: str) -> bool:
    """Whether the disk is encrypted. More lines can follow, with how far it is."""
    found = re.match(r"FileVault is (On|Off)(\.|, but .*)$", printed, re.MULTILINE)
    if found is None:
        raise _unknown("fdesetup", printed)
    return found[1] == "On"


def _firewall(printed: str) -> dict[str, bool]:
    """2 is on, with every incoming connection blocked."""
    found = re.fullmatch(r"Firewall is .+ \(State = ([012])\)", printed.strip())
    if found is None:
        raise _unknown("socketfilterfw", printed)
    return {"firewall": found[1] != "0", "firewall_block_all": found[1] == "2"}


def _power(printed: str) -> dict[str, int]:
    """A heading for each source of power, and a line for each of its settings, such as " sleep    10"."""
    values = {}
    source = None
    for line in printed.splitlines():
        if line in SOURCES:
            source = SOURCES[line][0]
            continue
        name, _, value = line.strip().partition(" ")
        if source is None or not line.startswith(" ") or (name in POWER and not value.strip().isdecimal()):
            raise _unknown("pmset", line)
        if name in POWER:
            values[f"power_{source}_{name}"] = int(value)
    if not values:
        raise _unknown("pmset", printed)
    return values


def _services(printed: str) -> dict[str, bool]:
    """launchd lists the services that somebody turned on or off. These two are off until somebody turns them on."""
    block = re.search(r"^\tdisabled services = \{\n(.*?)^\t\}$", printed, re.MULTILINE | re.DOTALL)
    if block is None:
        raise _unknown("launchctl", printed)
    states = {}
    for line in block[1].splitlines():
        found = re.fullmatch(r'\t\t"(.+)" => (enabled|disabled)', line)
        if found is None:
            raise _unknown("launchctl", line)
        states[found[1]] = found[2] == "enabled"
    return {name: states.get(service, False) for name, service in SERVICES.items()}


def _unknown(program: str, printed: str) -> KitrollError:
    return KitrollError(f"kitroll doesn't understand what {program} printed", unlogged=f":\n{printed.strip()}")
