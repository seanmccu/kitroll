"""The macOS settings on kitroll's list: which are saved, what is in settings.toml, and what a restore sets and
restarts. With a stand-in for defaults and killall, so that nothing of this Mac's is read or changed."""

import re
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from accounts import Account, restore, save, to_do

from kitroll import preferences
from kitroll.compare import compare, gaps
from kitroll.errors import KitrollError
from kitroll.macos_settings import MacosSettings, known
from kitroll.nested import KINDS
from kitroll.parts import NOT_KNOWN
from kitroll.runner import CommandFailed, Completed

DOCK, GLOBAL, SAVER = "com.apple.dock", "NSGlobalDomain", "com.apple.screensaver"
BLUETOOTH = "com.apple.driver.AppleBluetoothMultitouch"
DARK, AUTO = "AppleInterfaceStyle", "AppleInterfaceStyleSwitchesAutomatically"


@pytest.fixture
def mac(tmp_path: Path) -> Account:
    return Account(tmp_path)


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    path = tmp_path / "desktop"
    path.mkdir()
    return path


def test_a_save_has_what_was_changed_and_a_second_one_finds_nothing(mac: Account, folder: Path) -> None:
    mac.set(DOCK, {"autohide": True, "tilesize": 45, "orientation": "left", "mod-count": 7, "magnification": False})
    mac.set(GLOBAL, {"KeyRepeat": 2, "com.apple.mouse.scaling": 1.5, "NSNavRecentPlaces": ["x"]})
    mac.set("com.apple.Terminal", {"Default Window Settings": 'My "own"', "Startup Window Settings": "Clear Dark"})
    mac.set(SAVER, {"idleTime": 60})  # not where macOS looks for it
    mac.set(SAVER, {"idleTime": 300}, this_mac_only=True)
    assert save(mac, folder) == {}
    assert (folder / "settings.toml").read_text() == (
        "[NSGlobalDomain]\n"
        "KeyRepeat = 2  # key repeat rate: 2 is fast, 120 slow\n"
        '"com.apple.mouse.scaling" = 1.5  # mouse tracking speed\n'
        "\n"
        '["com.apple.Terminal"]\n'
        '"Default Window Settings" = "My \\"own\\""  # Terminal\'s default profile\n'
        "\n"
        '["com.apple.dock"]\n'
        "autohide = true  # hide the Dock automatically\n"
        'orientation = "left"  # the Dock\'s position: bottom, left or right\n'
        "tilesize = 45.0  # Dock size\n"
        "\n"
        '["currentHost com.apple.screensaver"]\n'
        "idleTime = 300  # seconds until the screen saver starts: 0 is never\n"
    )
    (comparison,) = compare([MacosSettings(mac)], folder, [], {})
    assert comparison.differences == () and MacosSettings(mac).gaps() == {}
    assert mac.restarted == [] and not any("import" in command for command in mac.ran)


def test_changing_one_setting_changes_one_line(mac: Account, folder: Path) -> None:
    mac.set(DOCK, {"autohide": True, "tilesize": 45.0, "orientation": "left"})
    save(mac, folder)
    before = (folder / "settings.toml").read_text().splitlines()
    mac.set(DOCK, {"autohide": 1, "tilesize": 50, "orientation": "left"})
    save(mac, folder)
    after = (folder / "settings.toml").read_text().splitlines()
    assert [(old, new) for old, new in zip(before, after, strict=True) if old != new] == [
        ("tilesize = 45.0  # Dock size", "tilesize = 50.0  # Dock size")
    ]
    # Back at the default, it is gone, and with the last one the file is too
    mac.set(DOCK, {"tilesize": 64})
    save(mac, folder)
    assert not (folder / "settings.toml").exists()


def test_the_names_that_skip_takes(mac: Account) -> None:
    mac.set(DOCK, {"autohide": True})
    mac.set("com.apple.Terminal", {"Default Window Settings": "Pro"})
    mac.set(SAVER, {"idleTime": 300}, this_mac_only=True)
    assert {item.name: item.group for item in MacosSettings(mac).read()} == {
        "setting com.apple.dock autohide": "setting com.apple.dock",
        "setting com.apple.Terminal Default Window Settings": "setting com.apple.Terminal",
        "setting currentHost com.apple.screensaver idleTime": "setting currentHost com.apple.screensaver",
    }


@pytest.mark.parametrize(
    ("domain", "name", "here", "saved"),
    [
        (DOCK, "autohide", True, True),
        (DOCK, "autohide", 1, True),
        (DOCK, "autohide", "YES", True),
        (DOCK, "autohide", "1", True),
        (DOCK, "autohide", 0, None),
        (DOCK, "autohide", "false", None),
        (DOCK, "tilesize", 45, 45.0),
        (DOCK, "tilesize", "45.5", 45.5),
        (DOCK, "tilesize", 64, None),
        ("com.apple.AppleMultitouchTrackpad", "Clicking", True, 1),
        ("com.apple.AppleMultitouchTrackpad", "Clicking", 1.0, 1),
        ("com.apple.AppleMultitouchTrackpad", "Clicking", False, None),
        (GLOBAL, "KeyRepeat", 5.0, None),
        # macOS leaves these unset, so somebody chose any value that is there
        (GLOBAL, "AppleICUForce24HourTime", False, False),
        (DOCK, "autohide-delay", 0, 0.0),
        # macOS has more than one default for these
        (DOCK, "tilesize", 52, None),
        (DOCK, "wvous-br-corner", 1, None),
        (DOCK, "wvous-br-corner", 14, None),
        (DOCK, "wvous-br-corner", 13, 13),
        ("com.apple.Terminal", "Default Window Settings", "Basic", None),
        # Only an iPhone goes back from Everyone by itself
        ("com.apple.sharingd", "DiscoverableMode", "Everyone", "Everyone"),
        ("com.apple.sharingd", "DiscoverableMode", "Contacts Only", None),
        ("com.apple.sharingd", "DiscoverableMode", "Off", "Off"),
        # Chosen while the Mac was set up
        (GLOBAL, "AppleLocale", "en_US", "en_US"),
        (GLOBAL, "AppleLanguages", ["en-US", "de-DE"], ["en-US", "de-DE"]),
        # macOS makes this one, with nothing in it
        ("com.apple.Spotlight", "DisabledUTTypes", [], None),
        ("com.apple.Spotlight", "DisabledUTTypes", ["public.movie"], ["public.movie"]),
    ],
)
def test_a_value_counts_and_not_its_type(domain: str, name: str, here: object, saved: object, mac: Account) -> None:
    mac.set(domain, {name: here})
    found = [item.value for item in MacosSettings(mac).read()]
    assert found == ([] if saved is None else [saved]) and [type(value) for value in found] == [
        type(value) for value in [saved] if value is not None
    ]


@pytest.mark.parametrize("value", ["wide", [1], {"a": 1}, b"x", datetime(2026, 1, 2)])
def test_a_value_that_makes_no_sense_waits_and_is_named(value: object, mac: Account, folder: Path) -> None:
    mac.set(DOCK, {"wvous-tl-corner": 4, "autohide": True})
    save(mac, folder)
    before = (folder / "settings.toml").read_text()
    mac.set(DOCK, {"wvous-tl-corner": value, "autohide": True})
    name, part = "setting com.apple.dock wvous-tl-corner", MacosSettings(mac)
    waiting = save(mac, folder)
    assert waiting.keys() == {name} and "add it to skip" in waiting[name]
    assert (folder / "settings.toml").read_text() == before
    part.read()
    assert part.gaps() == waiting
    # A restore sets it right
    assert restore(mac, folder)[name].problem is None and mac.here(DOCK)["wvous-tl-corner"] == 4


# Light and dark


@pytest.mark.parametrize(
    ("here", "saved"),
    [
        ({}, {}),
        ({DARK: "Dark"}, {DARK: "Dark", AUTO: False}),
        ({DARK: "Dark", AUTO: False}, {DARK: "Dark", AUTO: False}),
        # On Auto, macOS turns it on and off
        ({DARK: "Dark", AUTO: True}, {AUTO: True}),
        ({AUTO: True}, {AUTO: True}),
    ],
)
def test_dark_is_only_saved_when_somebody_chose_it(
    here: dict[str, object], saved: dict[str, object], mac: Account
) -> None:
    mac.set(GLOBAL, here)
    assert {item.name.split()[2]: item.value for item in MacosSettings(mac).read()} == saved


@pytest.mark.parametrize("wanted", [{DARK: "Dark"}, {AUTO: True}])
@pytest.mark.parametrize("here", [{}, {DARK: "Dark"}, {AUTO: True}, {DARK: "Dark", AUTO: True}])
def test_a_restore_turns_dark_or_auto_on_whatever_was_there(
    wanted: dict[str, object], here: dict[str, object], mac: Account, folder: Path
) -> None:
    mac.set(GLOBAL, wanted)
    save(mac, folder)
    mac.set(GLOBAL, here)
    restore(mac, folder)
    assert mac.here(GLOBAL).get(AUTO, False) == wanted.get(AUTO, False)
    assert DARK not in wanted or mac.here(GLOBAL)[DARK] == "Dark"
    assert to_do(mac, folder) == []


# The home folder


@pytest.mark.parametrize(
    ("name", "here", "saved", "there"),
    [
        ("location", "/Users/a b/Pictures/Shots", "~/Pictures/Shots", "/Users/other/Pictures/Shots"),
        ("location", "/Users/a b", "~", "/Users/other"),
        ("location", "/Users/a bc/Shots", "/Users/a bc/Shots", "/Users/a bc/Shots"),
        ("location", "/Volumes/Work", "/Volumes/Work", "/Volumes/Work"),
        ("NewWindowTargetPath", "file:///Users/a%20b/Code/", "file://~/Code/", "file:///Users/other/Code/"),
        ("NewWindowTargetPath", "file:///Volumes/Work/", "file:///Volumes/Work/", "file:///Volumes/Work/"),
        ("location-screenshot", "/Users/a b/Shots", "~/Shots", "/Users/other/Shots"),
        ("location-screenrecording", "/Users/a b/Shots", "~/Shots", "/Users/other/Shots"),
        ("com.apple.sound.beep.sound", "/Users/a b/Ping.aiff", "~/Ping.aiff", "/Users/other/Ping.aiff"),
        ("name", "~", "~", "~"),  # what screenshots are called, and no path
    ],
)
def test_a_path_in_the_home_folder_works_for_another_account(
    name: str, here: str, saved: str, there: str, mac: Account, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (domain,) = (domain for domain, settings in known().items() if name in settings)
    # Only what the account is called. The stand-in keeps its settings in the temporary folder all the same
    monkeypatch.setattr(preferences, "HOME", Path("/Users/a b"))
    mac.set(domain, {name: here})
    save(mac, folder)
    assert f' = "{saved}"  # ' in (folder / "settings.toml").read_text()
    monkeypatch.setattr(preferences, "HOME", Path("/Users/other"))
    mac.set(domain, {})
    restore(mac, folder)
    assert mac.here(domain) == {name: there} and to_do(mac, folder) == []


# Protected domains


def test_a_protected_domain_waits_and_the_others_go_on(mac: Account, folder: Path) -> None:
    mac.set("com.apple.TextEdit", {"RichText": False})
    mac.set(DOCK, {"autohide": True})
    save(mac, folder)
    mac.set("com.apple.TextEdit", {})
    mac.protect("com.apple.TextEdit")
    mac.set(DOCK, {"orientation": "left"})
    waiting = save(mac, folder)
    text = (folder / "settings.toml").read_text()
    assert "RichText = false" in text and "orientation" in text and "autohide" not in text
    assert waiting.keys() == {"setting com.apple.TextEdit RichText"}
    (why,) = waiting.values()
    assert why == "kitroll needs Full Disk Access to read it"
    # Also when nothing of it is saved, so that nobody takes it for unchanged. Under skip, it is left out on purpose
    assert gaps(compare([MacosSettings(mac)], folder, [], {}), []) == {"setting com.apple.TextEdit": why}
    assert gaps(compare([MacosSettings(mac)], folder, [], {}), ["setting com.apple.TextEdit"]) == {}


def test_each_domain_that_needs_full_disk_access_is_named_once(mac: Account, folder: Path) -> None:
    accessibility = "com.apple.universalaccess"
    mac.set(accessibility, {"reduceMotion": True, "stickyKey": True})
    mac.set(DOCK, {"autohide": True})
    mac.set(SAVER, {"idleTime": 300}, this_mac_only=True)
    save(mac, folder)
    part = MacosSettings(mac)
    items = part.load(folder)
    part.read()
    assert len(items) == 4 and part.protected(items) == []
    mac.protect("com.apple.TextEdit")
    mac.protect_from_changes(accessibility)
    (mac.home / "Library/Preferences/ByHost").chmod(0o555)
    # What can be read counts only for a restore that is about to set it
    part.read()
    assert part.protected([]) == ["setting com.apple.TextEdit"]
    assert part.protected(items) == [
        "setting com.apple.TextEdit",
        f"setting {accessibility}",
        f"setting currentHost {SAVER}",
    ]


# A domain that can't be read


class OneFails(Account):
    """defaults can't export a domain if its file has something that the XML of an export can't have, such as a null."""

    fails = "com.apple.finder"

    def run(self, args: Sequence[str], **more: Any) -> Completed:
        if args[0] == "defaults" and "export" in args and self.fails in args:
            raise CommandFailed("defaults export", "exit 1", "Error: Could not export domain")
        return super().run(args, **more)


def test_a_domain_that_cant_be_exported_waits_and_the_others_go_on(tmp_path: Path, folder: Path) -> None:
    finder = f"setting {OneFails.fails}"
    before = Account(tmp_path)
    before.set(OneFails.fails, {"ShowPathbar": True})
    save(before, folder)
    mac = OneFails(tmp_path)
    mac.set(DOCK, {"autohide": True})
    waiting = save(mac, folder)
    text = (folder / "settings.toml").read_text()
    assert "ShowPathbar = true" in text and "autohide = true" in text
    assert waiting == {f"{finder} ShowPathbar": "defaults export failed (exit 1)"}
    found = compare([MacosSettings(mac)], folder, [], waiting)
    assert gaps(found, []).keys() == {finder} and gaps(found, [finder]) == {}
    # Full Disk Access wouldn't help
    assert found[0].part.protected([]) == []


# Restore


def test_a_restore_sets_the_right_types_and_restarts_once_what_needs_it(mac: Account, folder: Path) -> None:
    wanted: dict[str, dict[str, Any]] = {
        DOCK: {"autohide": True, "tilesize": 45.5, "orientation": "left"},
        GLOBAL: {"KeyRepeat": 2, "AppleSpacesSwitchOnActivate": False, "NSQuitAlwaysKeepsWindows": True},
        "com.apple.finder": {"ShowPathbar": True},
    }
    for domain, settings in wanted.items():
        mac.set(domain, settings)
    mac.set(SAVER, {"idleTime": 300}, this_mac_only=True)
    save(mac, folder)
    mac.set(DOCK, {"mod-count": 7, "autohide": False, "magnification": True})
    mac.set(GLOBAL, {"AppleLanguages": ["en"]})
    mac.set(SAVER, {}, this_mac_only=True)
    mac.ran.clear()
    results = restore(mac, folder)
    assert len(results) == 7 and not any(result.problem for result in results.values())
    # What isn't in the folder stays
    assert mac.here(DOCK) == {"mod-count": 7, "magnification": True, **wanted[DOCK]}
    assert mac.here(GLOBAL) == {"AppleLanguages": ["en"], **wanted[GLOBAL]}
    assert mac.here(SAVER, this_mac_only=True) == {"idleTime": 300} and mac.here(SAVER) == {}
    assert [type(mac.here(DOCK)[name]) for name in ("autohide", "tilesize")] == [bool, float]
    # All settings of a domain in one call, and Finder isn't restarted: its setting was there
    writes = [command[-2] for command in mac.ran if "import" in command]
    assert sorted(writes) == sorted([DOCK, GLOBAL, SAVER])
    assert mac.restarted == ["Dock"] and mac.ran[-1] == ["killall", "Dock"]
    assert {name.split()[-1] for name, result in results.items() if result.sign_out} == {"KeyRepeat", "idleTime"}
    assert to_do(mac, folder) == [] and list(MacosSettings(mac).restore([])) == [] and mac.restarted == ["Dock"]


def test_a_domain_that_fails_stops_no_other_and_restarts_nothing(mac: Account, folder: Path) -> None:
    mac.set(DOCK, {"autohide": True, "orientation": "left"})
    mac.set("com.apple.finder", {"ShowPathbar": True})
    mac.set(GLOBAL, {"KeyRepeat": 2})
    save(mac, folder)
    for domain in (DOCK, "com.apple.finder", GLOBAL):
        mac.set(domain, {})
    mac.protect(DOCK, sandboxed=False)
    results = restore(mac, folder)
    failed = {name for name, result in results.items() if result.problem}
    assert failed == {"setting com.apple.dock autohide", "setting com.apple.dock orientation"}
    assert mac.here("com.apple.finder") == {"ShowPathbar": True} and mac.here(GLOBAL) == {"KeyRepeat": 2}
    assert mac.restarted == ["Finder"]
    assert [name for name, result in results.items() if result.sign_out] == ["setting NSGlobalDomain KeyRepeat"]


def test_what_macos_lets_only_be_read_waits_and_nothing_is_written(mac: Account, folder: Path) -> None:
    domain = "com.apple.universalaccess"
    mac.set(domain, {"reduceMotion": True})
    mac.set(DOCK, {"autohide": True})
    save(mac, folder)
    mac.set(domain, {"stickyKey": True})
    mac.set(DOCK, {})
    mac.protect_from_changes(domain)
    mac.ran.clear()
    problem = restore(mac, folder)[f"setting {domain} reduceMotion"].problem
    assert str(problem) == "kitroll needs Full Disk Access to change it"
    assert [command[-2] for command in mac.ran if "import" in command] == [DOCK]
    assert mac.here(domain) == {"stickyKey": True} and mac.here(DOCK) == {"autohide": True}
    assert [item.name for item in to_do(mac, folder)] == [f"setting {domain} reduceMotion"]


# settings.toml from elsewhere


def test_a_setting_that_isnt_on_the_list(mac: Account, folder: Path) -> None:
    """It can come from a Mac with a newer kitroll, or from before it was taken off the list."""
    text = '["com.apple.dock"]\nmade-up = "x"\n\n["com.apple.made-up"]\nsize = 1\n'
    (folder / "settings.toml").write_text(text)
    left = {"setting com.apple.dock made-up", "setting com.apple.made-up size"}
    assert {item.name: item.step for item in to_do(mac, folder)} == dict.fromkeys(left, NOT_KNOWN)
    # A Mac that never got it leaves it there. On one that has nothing to wait for, it goes
    mac.set(DOCK, {"autohide": True})
    waiting = dict.fromkeys(left, "")
    assert save(mac, folder, waiting) == waiting
    after = (folder / "settings.toml").read_text()
    assert after == text.replace("made-up =", "autohide = true  # hide the Dock automatically\nmade-up =", 1)
    assert save(mac, folder) == {} and "made-up" not in (folder / "settings.toml").read_text()


@pytest.mark.parametrize(
    ("text", "error"),
    [
        ('"com.apple.dock" = "secret"', r'settings.toml: "com.apple.dock" must be a table'),
        ('["com.apple.dock"]\nautohide = "secret"', r'settings.toml: autohide in \["com.apple.dock"\] has a value of'),
        ('["com.apple.dock"]\norientation = 5', r"orientation in .* has a value of another type than the setting"),
    ],
)
def test_a_file_that_was_changed_by_hand_is_an_error(text: str, error: str, mac: Account, folder: Path) -> None:
    (folder / "settings.toml").write_text(text)
    with pytest.raises(KitrollError, match=error) as raised:
        MacosSettings(mac).load(folder)
    assert "secret" not in str(raised.value)


# The list


def test_the_list_is_right_by_its_own_rules() -> None:
    settings = [(f"{domain} {name}", setting) for domain, names in known().items() for name, setting in names.items()]
    for name, setting in settings:
        if setting.kind in KINDS:
            assert setting.defaults in ((), ("Apple's own",)), name
        else:
            assert all(type(default) is setting.type for default in setting.defaults), name
        assert not (setting.restart and setting.sign_out), name
        assert setting.about and "#" not in setting.about and not setting.about.endswith("."), name


def test_a_gesture_is_on_the_list_in_every_place_that_system_settings_writes() -> None:
    """With only one of them, a wireless trackpad doesn't get it, and System Settings shows what was there before."""
    built_in, wireless = known()["com.apple.AppleMultitouchTrackpad"], known()[f"{BLUETOOTH}.trackpad"]
    clicks = {"FirstClickThreshold", "SecondClickThreshold", "ActuationStrength", "ActuateDetents", "ForceSuppressed"}
    assert {name: setting for name, setting in built_in.items() if name not in clicks} == wireless
    assert known()["com.apple.AppleMultitouchMouse"] == known()[f"{BLUETOOTH}.mouse"]
    # The third place has other names, and one for the three of tapping
    third = {
        "TrackpadRightClick": "enableSecondaryClick",
        "TrackpadCornerSecondaryClick": "trackpadCornerClickBehavior",
        "TrackpadThreeFingerDrag": "threeFingerDragGesture",
        "TrackpadFourFingerPinchGesture": "fourFingerPinchSwipeGesture",
        "TrackpadFiveFingerPinchGesture": "fiveFingerPinchSwipeGesture",
        "TrackpadPinch": "pinchGesture",
        "TrackpadRotate": "rotateGesture",
        "TrackpadScroll": "scrollBehavior",
    }
    taps = {"Clicking", "Dragging", "DragLock"}
    names = {third.get(name, name[8].lower() + name[9:]) for name in wireless.keys() - taps}
    there = {
        name for name in known()["currentHost NSGlobalDomain"] if re.match(r"com\.apple\.(trackpad|mouse)\.", name)
    }
    assert there == {f"com.apple.trackpad.{name}" for name in names} | {"com.apple.mouse.tapBehavior"}


def test_nothing_is_restarted_that_somebody_works_in() -> None:
    """macOS starts these again by itself. kitroll runs in Terminal, and an app can have unsaved documents."""
    restarts = {setting.restart for settings in known().values() for setting in settings.values()}
    assert restarts == {"", "ControlCenter", "Dock", "Finder", "SystemUIServer", "WindowManager"}


def test_the_docs_have_the_list_as_it_is() -> None:
    """Each domain has a heading and a table on the page. A row that is missing or old is shown as it has to be."""
    page = (Path(__file__).parents[1] / "docs/macos-settings.md").read_text(encoding="utf-8")
    sections = {part.partition("`")[0]: part for part in re.split(r"^### `", page, flags=re.MULTILINE)[1:]}
    there = {
        (domain, line) for domain, part in sections.items() for line in part.splitlines() if line.startswith("| `")
    }
    wanted = set()
    for domain, settings in known().items():
        for name, setting in settings.items():
            shown = [str(default) for default in setting.defaults]
            shown = [text.lower() if setting.type is bool else text.removesuffix(".0") for text in shown]
            default = " or ".join(f"`{text}`" for text in shown).replace("`Apple's own`", "Apple's own") or "not set"
            effect = "after signing out" if setting.sign_out else "when an app is opened again"
            effect = f"{setting.restart} restarts" if setting.restart else effect
            wanted.add((domain, f"| `{name}` | {setting.about} | {default} | {effect} |"))
    assert there == wanted


def test_a_value_is_in_no_repr(mac: Account) -> None:
    """So that it can't get in a log."""
    mac.set("com.apple.screencapture", {"name": "made-up-5ecret"})
    (item,) = MacosSettings(mac).read()
    assert item.value == "made-up-5ecret" and "5ecret" not in repr(item)
