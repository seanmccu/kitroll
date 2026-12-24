"""The settings that need an administrator: what the programs that read them print, what is in the checklist, and what a
person gets to do. With stand-ins for the programs, so that nothing of this Mac's is read."""

import re
from collections.abc import Callable
from pathlib import Path

import pytest
import system
from system import System, services

from kitroll import waiting
from kitroll.compare import apply, compare, still_waiting, store
from kitroll.errors import KitrollError
from kitroll.parts import Item, Result
from kitroll.system_settings import POWER, SETTINGS, SystemSettings


@pytest.fixture
def mac(tmp_path: Path) -> System:
    return System(tmp_path)


def values(mac: System) -> dict[str, object]:
    return {item.name.removeprefix("system "): item.value for item in SystemSettings(mac).read()}


LAPTOP = """\
Battery Power:
 Sleep On Power Button 1
 lowpowermode         1
 standby              1
 hibernatemode        3
 hibernatefile        /var/vm/sleepimage
 displaysleep         2
 lessbright           1
 sleep                1
AC Power:
 displaysleep         10
 sleep                0
 womp                 1
UPS Power:
 sleep                5
"""


def test_a_save_puts_them_in_the_checklist_and_a_second_one_finds_nothing(mac: System, tmp_path: Path) -> None:
    part, folder = SystemSettings(mac), tmp_path / "desktop"
    folder.mkdir()
    (folder / "checklist.toml").write_text('[download]\n"com.example.player" = "Player"  # a comment\n')
    store(compare([part], folder, [], {}), folder)
    assert (folder / "checklist.toml").read_text() == (
        '[download]\n"com.example.player" = "Player"  # a comment\n'
        "\n"
        "[system]\n"
        'computer_name = "Someone’s Mac Pro (2)"\n'
        "filevault = true\n"
        "firewall = false\n"
        "firewall_block_all = false\n"
        "power_ac_displaysleep = 10\n"
        "power_ac_sleep = 0\n"
        "remote_login = true\n"
        "screen_sharing = false\n"
    )
    (comparison,) = compare([part], folder, [], {})
    assert comparison.differences == ()
    part.store(folder, [])
    assert (folder / "checklist.toml").read_text() == '[download]\n"com.example.player" = "Player"  # a comment\n'


def test_the_checklist_goes_when_nothing_is_left(mac: System, tmp_path: Path) -> None:
    part = SystemSettings(mac)
    assert part.load(tmp_path) == []
    part.store(tmp_path, part.read())
    part.store(tmp_path, [])
    assert not (tmp_path / "checklist.toml").exists()


def test_a_laptop_has_power_settings_for_each_source(mac: System) -> None:
    """Only those that System Settings has too: the others depend on the model."""
    mac.set(system.POWER, LAPTOP)
    assert {name: value for name, value in values(mac).items() if name.startswith("power")} == {
        "power_battery_lowpowermode": 1,
        "power_battery_displaysleep": 2,
        "power_battery_lessbright": 1,
        "power_battery_sleep": 1,
        "power_ac_displaysleep": 10,
        "power_ac_sleep": 0,
        "power_ac_womp": 1,
        "power_ups_sleep": 5,
    }


@pytest.mark.parametrize(
    ("command", "printed", "expected"),
    [
        (system.NAME, 'A "good"  name \n', {"computer_name": 'A "good"  name '}),
        (system.FILEVAULT, "FileVault is Off.\n", {"filevault": False}),
        (
            system.FILEVAULT,
            "FileVault is On.\nEncryption in progress: Percent completed = 12\n",
            {"filevault": True},
        ),
        (
            system.FILEVAULT,
            "FileVault is Off, but will be enabled after the next restart.\n",
            {"filevault": False},
        ),
        (
            system.FIREWALL,
            "Firewall is enabled. (State = 1) \n",
            {"firewall": True, "firewall_block_all": False},
        ),
        (
            system.FIREWALL,
            "Firewall is enabled. (State = 2) \n",
            {"firewall": True, "firewall_block_all": True},
        ),
        (
            system.SERVICES,
            services('"com.apple.screensharing" => enabled', '"com.openssh.sshd" => disabled'),
            {"screen_sharing": True, "remote_login": False},
        ),
        # Nobody has touched either on this one
        (system.SERVICES, services(), {"screen_sharing": False, "remote_login": False}),
        (
            system.SERVICES,
            services('"com.openssh.sshd" => enabled') + '\tlogin item associations = {\n\t\t"x" => "y"\n\t}\n',
            {"screen_sharing": False, "remote_login": True},
        ),
    ],
)
def test_what_the_programs_print(command: str, printed: str, expected: dict[str, object], mac: System) -> None:
    mac.set(command, printed)
    found = values(mac)
    assert {name: found[name] for name in expected} == expected


@pytest.mark.parametrize(
    ("command", "printed", "program"),
    [
        (system.NAME, "\n", "scutil"),
        (system.FILEVAULT, "", "fdesetup"),
        (system.FILEVAULT, "FileVault is Unknown.\n", "fdesetup"),
        (system.FILEVAULT, "Error: FileVault is On.\n", "fdesetup"),
        (system.FIREWALL, "", "socketfilterfw"),
        (system.FIREWALL, "Firewall is enabled. (State = 3)\n", "socketfilterfw"),
        (system.POWER, "", "pmset"),
        (system.POWER, "AC Power:\n", "pmset"),
        (system.POWER, "AC Power:\n standby 1\n", "pmset"),
        (system.POWER, " sleep 1\n", "pmset"),
        (system.POWER, "Solar Power:\n sleep 1\n", "pmset"),
        (system.POWER, "AC Power:\n sleep 1\n displaysleep never\n", "pmset"),
        (system.POWER, "AC Power:\n sleep 1 (sleep prevented by x)\n", "pmset"),
        (system.SERVICES, "", "launchctl"),
        (system.SERVICES, services('"com.openssh.sshd" => false'), "launchctl"),
        (system.SERVICES, services("com.openssh.sshd = enabled"), "launchctl"),
    ],
)
def test_output_that_looks_different_is_an_error_and_not_off(
    command: str, printed: str, program: str, mac: System, tmp_path: Path
) -> None:
    """Or a save would write down what isn't so. The error shows the output, and the log doesn't."""
    part = SystemSettings(mac)
    part.store(tmp_path, part.read())
    before = (tmp_path / "checklist.toml").read_text()
    mac.set(command, printed)
    comparisons = compare([part], tmp_path, [], {})
    problem = comparisons[0].problem
    assert str(problem) == f"kitroll doesn't understand what {program} printed"
    assert problem and problem.unlogged.strip(":\n ") in printed
    store(comparisons, tmp_path)
    assert (tmp_path / "checklist.toml").read_text() == before


def test_on_a_mac_that_differs_it_waits_for_a_person(mac: System, tmp_path: Path) -> None:
    part, folder, left = SystemSettings(mac), tmp_path / "desktop", tmp_path / "waiting.json"
    results = list[Result]()
    part.store(folder, part.read())
    mac.set(system.NAME, "mac\n")
    mac.set(system.POWER, "AC Power:\n displaysleep 10\n sleep 1\n")
    apply(compare([part], folder, [], None), left, results.append)
    assert results == [] and list(part.apply([])) == []  # kitroll doesn't do these
    steps = {
        "system computer_name": "set the Mac's name in System Settings > General > About",
        "system power_ac_sleep": "run sudo pmset -c sleep with this value (minutes until the Mac sleeps: 0 is never)",
    }
    assert waiting.read(left) == steps

    def after_a_save() -> dict[str, str]:
        found = compare([part], folder, [], waiting.read(left))
        store(found, folder)
        waiting.write(left, still_waiting(found))
        return still_waiting(found)

    assert after_a_save() == steps
    mac.set(system.NAME, "Someone’s Mac Pro (2)\n")
    assert after_a_save().keys() == {"system power_ac_sleep"}
    mac.set(system.POWER, "AC Power:\n displaysleep 10\n sleep 0\n")
    assert after_a_save() == {}


def test_every_step_says_where_and_never_the_value() -> None:
    """A step is logged, and in the output of status --json."""
    for name, (_, step) in SETTINGS.items():
        assert "System Settings > " in step or re.match(r"run sudo pmset -[bcu] \w+ with this value \(", step), name
    assert len(SETTINGS) == 6 + 3 * len(POWER)


def test_the_docs_have_every_setting() -> None:
    page = (Path(__file__).parents[1] / "docs/settings-repo.md").read_text(encoding="utf-8")
    fixed = {name for name in SETTINGS if not name.startswith("power_")}
    assert [name for name in sorted(fixed | set(POWER)) if f"`{name}`" not in page] == []


def test_a_value_is_in_no_repr(mac: System) -> None:
    """So that it can't get in a log."""
    assert "Someone" not in repr(SystemSettings(mac).read())


@pytest.fixture
def written(tmp_path: Path) -> Callable[[str], Path]:
    def write(text: str) -> Path:
        (tmp_path / "checklist.toml").write_text(text)
        return tmp_path

    return write


@pytest.mark.parametrize(
    ("text", "error"),
    [
        ('system = "secret"', "checklist.toml: system must be a table"),
        ("[system]\ncolour = 1", r"checklist.toml: colour in \[system\] isn't a setting that kitroll knows"),
        ("[system]\nfilevault = 1", r"filevault in \[system\] isn't a setting that kitroll knows, or has a value"),
        ("[system]\npower_ac_sleep = true", r"power_ac_sleep in \[system\] isn't a setting that kitroll knows"),
        ('[system]\nremote_login = "secret"', r"remote_login in \[system\] isn't a setting that kitroll knows"),
    ],
)
def test_a_checklist_that_was_changed_by_hand_is_an_error(
    text: str, error: str, written: Callable[[str], Path], mac: System
) -> None:
    folder = written(text)
    with pytest.raises(KitrollError, match=error) as raised:
        SystemSettings(mac).load(folder)
    assert "secret" not in str(raised.value)


def test_nothing_is_missed_or_unsure(mac: System) -> None:
    part = SystemSettings(mac)
    assert part.gaps() == {} and part.why_unsure(Item("system filevault", True)) is None
