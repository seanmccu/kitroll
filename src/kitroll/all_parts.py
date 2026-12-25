"""The one list of the parts of a Mac's setup. A new part adds itself here, and changes nothing else in the core."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from kitroll.app_commands import AppCommands
from kitroll.app_settings import AppSettings
from kitroll.apps import Apps
from kitroll.config_files import ConfigFiles
from kitroll.machine_file import MachineFile
from kitroll.macos_settings import MacosSettings
from kitroll.parts import Part
from kitroll.runner import Runner
from kitroll.system_settings import SystemSettings


@dataclass(frozen=True)
class Mac:
    """What a part gets to work with."""

    home: Path  # the user's home folder
    runner: Runner  # runs programs
    choices: MachineFile  # what the user decided in kitroll.toml
    approvals: Path  # the file that says which commands in it may run on this Mac (approved.py)


# In the order in which they are saved and applied: the apps before their settings
PARTS: tuple[Callable[[Mac], Part], ...] = (
    lambda mac: ConfigFiles(mac.home, mac.choices.files),
    lambda mac: Apps(mac.home, mac.runner, mac.choices),
    lambda mac: MacosSettings(mac.runner),
    lambda mac: AppSettings(mac.runner, mac.choices),
    lambda mac: AppCommands(mac.home, mac.runner, mac.choices, mac.approvals),
    lambda mac: SystemSettings(mac.runner),
)


def parts_of(mac: Mac) -> list[Part]:
    return [part(mac) for part in PARTS]
