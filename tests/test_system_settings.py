"""The settings that need an administrator: what the programs that read them print, what is in the checklist, and what a
person gets to do. With stand-ins for the programs, so that nothing of this Mac's is read."""

import re
from collections.abc import Callable
from pathlib import Path

import pytest
import system
from shelf import keep_nothing
from system import System, services

from kitroll import waiting
from kitroll.compare import compare, restore, still_waiting, store
from kitroll.errors import KitrollError
from kitroll.parts import NOT_KNOWN, Item, Result
from kitroll.system_settings import POWER, SETTINGS, SOURCES, SystemSettings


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
 displaysleep         10
 lessbright           1
 sleep                1
AC Power:
 displaysleep         2
 sleep                0
 womp                 0
UPS Power:
 sleep                5
 womp                 0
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
        "power_ac_sleep = 0\n"
        "remote_login = true\n"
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


def test_a_laptop_has_power_settings_for_each_source_each_with_its_own_defaults(mac: System) -> None:
    """Only those that System Settings has too: the others depend on the model."""
    mac.set(system.POWER, LAPTOP)
    mac.set(system.SERVICES, services())
    assert values(mac) == {
        "power_battery_lowpowermode": 1,
        "power_battery_displaysleep": 10,
        "power_ac_displaysleep": 2,
        "power_ac_sleep": 0,
        "power_ac_womp": 0,
        "power_ups_sleep": 5,
    }


# As a Mac prints them that nobody has changed, from Apple's IOPMEnergyPrefs.c
APPLE_SILICON = """\
AC Power:
 autorestart 0\n autorestartatconnect 0\n disksleep 10\n displaysleep 10\n lessbright 0\n lowpowermode 0
 powernap 1\n sleep 1\n womp 1
Battery Power:
 autorestart 0\n disksleep 10\n displaysleep 2\n lessbright 1\n powermode 0\n powernap 1\n sleep 1\n womp 0
UPS Power:
 autorestart 0\n disksleep 10\n displaysleep 2\n lessbright 1\n powernap 0\n sleep 1\n womp 0
"""


@pytest.mark.parametrize(
    "printed",
    [
        APPLE_SILICON,
        APPLE_SILICON.replace(" sleep 1\n", " sleep 2147483647\n"),  # a VM
        APPLE_SILICON.replace("lessbright 1\n powernap 0", "lessbright 1\n powernap 1"),  # a UPS, as for a battery
    ],
)
def test_a_mac_that_nobody_changed_has_nothing_to_save(printed: str, mac: System, tmp_path: Path) -> None:
    mac.set(system.POWER, printed)
    mac.set(system.SERVICES, services())
    part = SystemSettings(mac)
    assert part.read() == []
    store(compare([part], tmp_path, [], {}), tmp_path)
    assert not (tmp_path / "checklist.toml").exists()


def test_what_is_a_default_only_on_intel_is_saved(mac: System) -> None:
    """kitroll needs Apple silicon, so there somebody chose it."""
    mac.set(system.SERVICES, services())
    mac.set(system.POWER, "AC Power:\n powernap 1\n sleep 10\nBattery Power:\n powernap 0\n sleep 10\n")
    assert values(mac) == {"power_ac_sleep": 10, "power_battery_powernap": 0, "power_battery_sleep": 10}


def test_a_setting_that_is_put_back_leaves_the_folder(mac: System, tmp_path: Path) -> None:
    part = SystemSettings(mac)
    store(compare([part], tmp_path, [], {}), tmp_path)
    mac.set(system.POWER, APPLE_SILICON)
    store(compare([part], tmp_path, [], {}), tmp_path)
    assert (tmp_path / "checklist.toml").read_text() == "[system]\nremote_login = true\n"
    mac.set(system.SERVICES, services('"com.openssh.sshd" => disabled'))
    store(compare([part], tmp_path, [], {}), tmp_path)
    assert not (tmp_path / "checklist.toml").exists()


@pytest.mark.parametrize(
    ("command", "printed", "on"),
    [
        (system.FIREWALL, "Firewall is enabled. (State = 1) \n", {"firewall", "remote_login"}),
        (system.FIREWALL, "Firewall is enabled. (State = 2) \n", {"firewall", "firewall_block_all", "remote_login"}),
        (
            system.SERVICES,
            services('"com.apple.screensharing" => enabled', '"com.openssh.sshd" => disabled'),
            {"screen_sharing"},
        ),
        # Nobody has touched either on this one
        (system.SERVICES, services(), set()),
        (
            system.SERVICES,
            services('"com.openssh.sshd" => enabled') + '\tlogin item associations = {\n\t\t"x" => "y"\n\t}\n',
            {"remote_login"},
        ),
    ],
)
def test_sharing_and_the_firewall_are_saved_if_they_are_on(
    command: str, printed: str, on: set[str], mac: System
) -> None:
    mac.set(command, printed)
    assert values(mac) == dict.fromkeys(on, True) | {"power_ac_sleep": 0}


@pytest.mark.parametrize(
    ("command", "printed", "program"),
    [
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
    """Or a save would take it out of the folder. The error shows the output, and the log doesn't."""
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
    mac.set(system.SERVICES, services())
    mac.set(system.POWER, "AC Power:\n displaysleep 10\n sleep 1\n")
    restore(compare([part], folder, [], None), left, keep_nothing, results.append)
    assert results == [] and list(part.restore([])) == []  # kitroll doesn't do these
    steps = {
        "system power_ac_sleep": "run sudo pmset -c sleep with this value (minutes until the Mac sleeps: 0 is never)",
        "system remote_login": "set Remote Login in System Settings > General > Sharing",
    }
    assert waiting.read(left) == steps

    def after_a_save() -> dict[str, str]:
        found = compare([part], folder, [], waiting.read(left))
        store(found, folder)
        waiting.write(left, still_waiting(found))
        return still_waiting(found)

    assert after_a_save() == steps
    mac.set(system.SERVICES, services('"com.openssh.sshd" => enabled'))
    assert after_a_save().keys() == {"system power_ac_sleep"}
    mac.set(system.POWER, "AC Power:\n displaysleep 10\n sleep 0\n")
    assert after_a_save() == {}


def test_every_step_says_where_and_never_the_value() -> None:
    """A step is logged, and in the output of status --json."""
    for name, setting in SETTINGS.items():
        by_hand = re.match(r"run sudo pmset -[bcu] \w+ with this value \(", setting.step.text)
        assert "System Settings > " in setting.step.text or by_hand, name
        assert (setting.step.opens is None) == bool(by_hand), name
    assert len(SETTINGS) == 4 + len(SOURCES) * len(POWER)


def test_a_step_opens_the_pane_of_system_settings_that_has_the_setting() -> None:
    address = "x-apple.systempreferences:com.apple."
    assert {name: s.step.opens and s.step.opens.address for name, s in SETTINGS.items() if s.step.opens} == {
        "firewall": f"{address}Network-Settings.extension?Firewall",
        "firewall_block_all": f"{address}Network-Settings.extension?Firewall",
        "remote_login": f"{address}Sharing-Settings.extension?Services_RemoteLogin",
        "screen_sharing": f"{address}Sharing-Settings.extension?Services_ScreenSharing",
    }


def test_a_step_that_opens_a_sheet_says_to_close_it() -> None:
    """Until then the next step opens nothing, and nothing says so."""
    says = {name for name, s in SETTINGS.items() if s.step.opens and "Done" in s.step.opens.then}
    assert says == {"remote_login", "screen_sharing"}


def test_the_docs_have_every_setting_and_the_defaults() -> None:
    page = (Path(__file__).parents[1] / "docs/settings-repo.md").read_text(encoding="utf-8")
    assert [name for name in SETTINGS if not name.startswith("power_") and f"| `{name}` |" not in page] == []
    wanted = []
    for name, (about, *defaults) in POWER.items():
        shown = [" or ".join(f"`{default}`" for default in of_source) for of_source in defaults]
        wanted.append(f"| `{name}` | {about} | {' | '.join(shown)} |")
    assert [row for row in wanted if row not in page.splitlines()] == []


def test_a_value_is_in_no_repr(mac: System) -> None:
    """So that it can't get in a log."""
    mac.set(system.POWER, "AC Power:\n sleep 1234\n")
    items = SystemSettings(mac).read()
    assert items and "1234" not in repr(items)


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
        ("[system]\nfirewall = 1", r"checklist.toml: firewall in \[system\] has a value of another type"),
        ("[system]\npower_ac_sleep = true", r"power_ac_sleep in \[system\] has a value of another type"),
        ('[system]\nremote_login = "secret"', r"remote_login in \[system\] has a value of another type"),
    ],
)
def test_a_checklist_that_was_changed_by_hand_is_an_error(
    text: str, error: str, written: Callable[[str], Path], mac: System
) -> None:
    folder = written(text)
    with pytest.raises(KitrollError, match=error) as raised:
        SystemSettings(mac).load(folder)
    assert "secret" not in str(raised.value)


def test_a_setting_that_kitroll_doesnt_know(mac: System, written: Callable[[str], Path]) -> None:
    """It can come from a Mac with a newer kitroll, or from before it was taken out, as FileVault was."""
    folder, part = written('[system]\ncolour = "x"\nfilevault = true\nremote_login = true\n'), SystemSettings(mac)
    assert {item.name: item.step for item in part.load(folder)} == {
        "system colour": NOT_KNOWN,
        "system filevault": NOT_KNOWN,
        "system remote_login": SETTINGS["remote_login"].step,
    }
    # Nobody has to set the value of one that this kitroll doesn't know
    assert [item.to_set for item in part.load(folder)] == ["", "", "on"]
    # A Mac that never got it leaves it there. On one that has nothing to wait for, it goes
    store(compare([part], folder, [], None), folder)
    text = (folder / "checklist.toml").read_text()
    assert text == '[system]\ncolour = "x"\nfilevault = true\npower_ac_sleep = 0\nremote_login = true\n'
    store(compare([part], folder, [], {}), folder)
    assert (folder / "checklist.toml").read_text() == "[system]\npower_ac_sleep = 0\nremote_login = true\n"


def test_a_default_that_somebody_wrote_in_the_folder_is_no_step(mac: System, written: Callable[[str], Path]) -> None:
    """The step would never go away, since a Mac at its default has no such item."""
    folder = written("[system]\nfirewall = false\npower_ac_sleep = 1\nremote_login = true\n")
    assert [item.name for item in SystemSettings(mac).load(folder)] == ["system remote_login"]


def test_nothing_is_missed_or_unsure(mac: System) -> None:
    part = SystemSettings(mac)
    assert part.gaps() == {} and part.why_unsure(Item("system firewall", True)) is None
