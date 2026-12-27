"""The macOS settings that only an administrator can change: power, sharing and the firewall. kitroll reads them, which
needs no password, saves those that somebody chose, and never sets them. In a Mac's folder they are in checklist.toml,
and each has a step for a person, for a Mac that differs.

What a program prints is only taken if it looks as expected. Anything else is an error: a setting that is taken for off
would be taken out of the folder."""

import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from kitroll import files, toml_file
from kitroll.errors import KitrollError
from kitroll.parts import NOT_KNOWN, Commands, Item, Result, Step, on_screen, pane
from kitroll.runner import Runner

CHECKLIST, SYSTEM = "checklist.toml", "system"  # the file, and the table in it
FIREWALL = "/usr/libexec/ApplicationFirewall/socketfilterfw"
# Where System Settings has them. Each was opened on macOS 27.2.1. The one for the firewall opens Network, which has it
NETWORK, SHARING = "com.apple.Network-Settings.extension?Firewall", "com.apple.Sharing-Settings.extension"
# Each service opens in a sheet over Sharing. While one is open, no other address does anything, and open still ends
# with 0
CLOSE = "then close it with Done: until then, no other pane opens"


@dataclass(frozen=True)
class Setting:
    type: type
    step: Step  # what a person does to set it
    defaults: tuple[object, ...] = (False,)  # what macOS has if nobody chose a value


# pmset has the settings for each source of power apart: its heading, what kitroll calls it, and pmset's option for it
SOURCES = {"AC Power:": ("ac", "-c"), "Battery Power:": ("battery", "-b"), "UPS Power:": ("ups", "-u")}
SLEEP = (1, 10, 2147483647)  # on Apple silicon, on Intel, and in a VM
# The settings of pmset that System Settings has too, by pmset's names: what the value is, and the defaults for each of
# the SOURCES, from Apple's IOPMEnergyPrefs.c. The others, such as hibernatemode, depend on the model: on another Mac,
# each would be a step that nobody should do
POWER: dict[str, tuple[str, tuple[int, ...], tuple[int, ...], tuple[int, ...]]] = {
    "autorestart": ("start up after a power failure: 1 is on", (0,), (0,), (0,)),
    "autorestartatconnect": ("start up when power is connected: 1 is on", (0,), (0,), (0,)),
    "disksleep": ("minutes until hard disks sleep: 0 is never", (10,), (10,), (10,)),
    "displaysleep": ("minutes until the display turns off: 0 is never", (10,), (2,), (2,)),
    "lessbright": ("dim the display a little: 1 is on", (0,), (1,), (1,)),
    "lowpowermode": ("Low Power Mode: 1 is on", (0,), (0,), (0,)),
    "powermode": ("energy mode: 0 is automatic, 1 low power, 2 high power", (0,), (0,), (0,)),
    # On a battery it is off on Intel. For a UPS macOS has it off, or takes what it has for a battery
    "powernap": ("Power Nap: 1 is on", (1,), (1, 0), (0, 1)),
    "sleep": ("minutes until the Mac sleeps: 0 is never", SLEEP, SLEEP, SLEEP),
    "womp": ("wake for network access: 1 is on", (1,), (0,), (0,)),
}
# Each setting by its name in the file
SETTINGS = {
    "firewall": Setting(bool, Step("set the firewall", "in System Settings > Network > Firewall", pane(NETWORK))),
    "firewall_block_all": Setting(
        bool,
        Step("set Block all incoming connections", "in System Settings > Network > Firewall > Options", pane(NETWORK)),
    ),
    "remote_login": Setting(
        bool,
        Step(
            "set Remote Login",
            "in System Settings > General > Sharing",
            pane(f"{SHARING}?Services_RemoteLogin", CLOSE),
        ),
    ),
    "screen_sharing": Setting(
        bool,
        Step(
            "set Screen Sharing",
            "in System Settings > General > Sharing",
            pane(f"{SHARING}?Services_ScreenSharing", CLOSE),
        ),
    ),
} | {
    f"power_{source}_{name}": Setting(
        int, Step(f"run sudo pmset {option} {name}", f"with this value ({about})"), default
    )
    for name, (about, *defaults) in POWER.items()
    for (source, option), default in zip(SOURCES.values(), defaults, strict=True)
}
# The services behind two of them, as launchd calls them
SERVICES = {"remote_login": "com.openssh.sshd", "screen_sharing": "com.apple.screensharing"}


class SystemSettings:
    noun = "system setting"

    def __init__(self, runner: Runner) -> None:
        self._runner = runner

    def commands(self) -> Mapping[str, Commands]:
        return {}

    def read(self) -> list[Item]:
        return _chosen(
            {
                **_firewall(self._ask(FIREWALL, "--getglobalstate")),
                **_power(self._ask("pmset", "-g", "custom")),
                **_services(self._ask("launchctl", "print-disabled", "system")),
            }
        )

    def _ask(self, *command: str) -> str:
        return self._runner.run(command).stdout.decode("utf-8", "replace")

    def to_close(self, items: Sequence[Item]) -> Sequence[str]:
        return ()

    def apply(self, items: Sequence[Item]) -> Iterator[Result]:
        """Nothing: every item has a step, so the core gives this none."""
        return iter(())

    def replaced(self, items: Sequence[Item]) -> Sequence[Item]:
        return ()

    def to_do(self, waits: Sequence[tuple[Item, str]]) -> Mapping[str, Step]:
        return {}

    def load(self, folder: Path) -> list[Item]:
        checklist = folder / CHECKLIST
        values = (toml_file.read(checklist) or {}).get(SYSTEM, {})
        if not isinstance(values, dict):
            raise KitrollError(f"{checklist}: {SYSTEM} must be a table")
        for name, value in values.items():
            # type, since True is an int too
            if name in SETTINGS and type(value) is not SETTINGS[name].type:
                raise KitrollError(
                    f"{checklist}: {toml_file.quote_key(name)} in [{SYSTEM}] has a value of another type than the "
                    "setting"
                )
        return _chosen(values)

    def store(self, folder: Path, items: Sequence[Item]) -> None:
        checklist = folder / CHECKLIST
        text = checklist.read_text(encoding="utf-8") if checklist.exists() else ""
        values = {item.name.partition(" ")[2]: item.value for item in items}
        files.replace_or_remove(checklist, toml_file.with_table(text, SYSTEM, values))

    def gaps(self) -> dict[str, str]:
        return {}

    def protected(self, items: Sequence[Item]) -> Sequence[str]:
        return ()

    def why_unsure(self, item: Item) -> str | None:
        return None

    def needs_first(self, item: Item) -> None:
        return None


def _chosen(values: Mapping[str, object]) -> list[Item]:
    """The items for these values, without those at a default. The folder can have one of those if somebody wrote it by
    hand: its step would never go away, since a Mac at its default has no such item."""
    return [
        Item(f"{SYSTEM} {name}", value, on_screen(value), step=setting.step if setting else NOT_KNOWN)
        for name, value in values.items()
        if (setting := SETTINGS.get(name)) is None or value not in setting.defaults
    ]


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
