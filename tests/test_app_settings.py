"""The settings of apps that aren't Apple's: which are saved, what is in a Mac's folder, what a restore sets, and which
apps are gaps.
All apps are made up, and defaults and the apps that run are stand-ins."""

import json
import re
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime
from pathlib import Path

import pytest
from bundles import install
from defaults import Defaults
from desktop import Desktop

from kitroll import preferences
from kitroll.app_settings import AppSettings
from kitroll.casks import Cask
from kitroll.compare import Comparison, compare, gaps, still_waiting, store
from kitroll.errors import KitrollError
from kitroll.full_disk_access import STARTED_BY
from kitroll.machine_file import App, MachineFile
from kitroll.parts import Item, Step
from kitroll.runner import Completed

ROOT = Path(__file__).resolve().parents[1]
VIEWER, EDITOR = "com.example.viewer", "com.example.editor"


class Mac(Defaults):
    """A Mac with apps in /Applications, some of which run."""

    def __init__(self, home: Path, applications: Path) -> None:
        super().__init__(home)
        self.home = home
        self.applications, self.desktop = applications, Desktop()
        self.asked: list[str] = []  # each domain that was read or written
        self.written: list[str] = []  # each domain that was written, each time

    def install(self, name: str, identifier: str, settings: Mapping[str, object] | None = None) -> Path:
        if settings is not None:
            self.set(identifier, settings)
        return install(self.applications, name, identifier)

    def run(
        self,
        args: Sequence[str],
        *,
        input: bytes = b"",
        env: Mapping[str, str] | None = None,
        cwd: Path | None = None,
        timeout: float | None = None,
        check: bool = True,
    ) -> Completed:
        if args[0] == "osascript":
            return self.desktop.run(args, input=input, timeout=timeout)
        if args[0] == "defaults":
            self.asked.append(args[2])
            if args[1] == "import":
                self.written.append(args[2])
        return super().run(args, input=input, check=check)


@pytest.fixture
def mac(tmp_path: Path, applications: Path) -> Mac:
    return Mac(tmp_path, applications)


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    path = tmp_path / "desktop"
    path.mkdir()
    return path


def part_of(mac: Mac, choices: MachineFile | None = None, casks: Sequence[Cask] = ()) -> AppSettings:
    return AppSettings(mac.home, mac, choices or MachineFile(), lambda: casks)


def look(
    mac: Mac, folder: Path, waiting: Mapping[str, str] | None = None, choices: MachineFile | None = None
) -> Comparison:
    (found,) = compare([part_of(mac, choices)], folder, [], waiting)
    return found


def save(mac: Mac, folder: Path, choices: MachineFile | None = None) -> dict[str, str]:
    """Save this Mac to its folder, and return what waits."""
    found = [look(mac, folder, {}, choices)]
    store(found, folder)
    return still_waiting(found)


def restore(mac: Mac, folder: Path, meanwhile: Callable[[], object] = lambda: None) -> tuple[list[str], dict[str, str]]:
    """Restore the folder, and return which apps the user was told to close first, and why each item that failed did.
    meanwhile is what happens in between."""
    found = look(mac, folder)
    items = [change.saved for change in found.differences if change.saved]
    said = list(found.part.to_close(items))
    meanwhile()
    results = list(found.part.restore(items))
    assert [result.name for result in results] == [item.name for item in items]
    return said, {result.name: str(result.problem) for result in results if result.problem}


# What is saved


def test_a_save_has_what_was_chosen_and_a_second_one_finds_nothing(
    mac: Mac, folder: Path, logged: Callable[[], str]
) -> None:
    mac.install(
        "Viewer",
        VIEWER,
        {
            "theme": "made-up-value",
            "zoom level": 1.5,
            "tabs": True,
            "tools": ["open", "save"],
            "brushes": {"Fine": {"width": 0.5}},
            "NSUserKeyEquivalents": {"Show Password": "@~p"},
            "AppleLanguages": ["de-DE"],
            # None of these
            "licenseKey": "made-up-license",
            "mia@example.com": "made-up-text",
            "NSWindow Frame Main": "0 0 800 600",
            "lastOpened": datetime(2026, 12, 24),
            "": True,
        },
    )
    mac.install("Editor", EDITOR, {"launchCount": 7})
    mac.install("Empty", "com.example.empty")
    assert save(mac, folder) == {}
    assert (folder / "settings.toml").read_text() == (
        '["com.example.viewer"]\n'
        'AppleLanguages = ["de-DE"]\n'
        "tabs = true\n"
        'theme = "made-up-value"\n'
        'tools = ["open", "save"]\n'
        '"zoom level" = 1.5\n'
    )
    data = preferences.from_xml(mac, folder / "data/com.example.viewer.plist")
    assert data == {"brushes": {"Fine": {"width": 0.5}}, "NSUserKeyEquivalents": {"Show Password": "@~p"}}
    again = look(mac, folder, {})
    assert again.differences == () and again.part.gaps().keys() == {f"setting {EDITOR}", "setting com.example.empty"}

    log = logged()
    assert "com.example.viewer: licenseKey isn't saved: may be private\n" in log
    assert "com.example.viewer: lastOpened isn't saved: the app's own state\n" in log
    assert "com.example.editor: launchCount isn't saved: the app's own state\n" in log
    assert "made-up" not in log and "mia@" not in log


def test_every_setting_has_a_name_and_an_app_is_only_taken_as_a_whole(mac: Mac) -> None:
    mac.install("Viewer", VIEWER, {"zoom level": 1.5, "tabs": False})
    items = part_of(mac).read()
    assert sorted(items, key=lambda item: item.name, reverse=True) == [
        Item(f"setting {VIEWER} zoom level", 1.5, "1.5", f"setting {VIEWER}", whole=True),
        Item(f"setting {VIEWER} tabs", False, "off", f"setting {VIEWER}", whole=True),
    ]


@pytest.mark.parametrize("value", ["a long text " * 6, "two\nlines", "\x1b[2J", ["a"], {"a": 1}])
def test_a_value_that_doesnt_fit_on_a_line_isnt_shown(value: object, mac: Mac) -> None:
    mac.install("Viewer", VIEWER, {"theme": value})
    (item,) = part_of(mac).read()
    assert item.value == value and item.shown == ""


def test_apples_apps_are_left_to_the_macos_settings_and_an_app_is_read_once(mac: Mac, applications: Path) -> None:
    mac.install("Pages", "com.apple.Pages", {"theme": "dark"})
    mac.install("Global", "NSGlobalDomain", {"theme": "dark"})
    mac.install("Viewer", VIEWER, {"theme": "dark"})
    install(applications / "Old", "Viewer", VIEWER)
    install(applications, "Nothing", 7)
    part = part_of(mac)
    assert [item.name for item in part.read()] == [f"setting {VIEWER} theme"]
    assert mac.asked == [VIEWER] and part.gaps() == {}


@pytest.mark.parametrize(
    "identifier",
    ["../viewer", "/Library/viewer", "a/b", "-g", ".GlobalPreferences", "Apple Global Domain", "com.x\n", "ü"],
)
def test_an_identifier_that_isnt_one_is_refused(identifier: str, mac: Mac) -> None:
    """defaults would take it for a path or for the settings of all apps, or no file could have the name."""
    install(mac.applications, "Odd", identifier)
    mac.install("Viewer", VIEWER, {"theme": "dark"})
    part = part_of(mac)
    assert [item.group for item in part.read()] == [f"setting {VIEWER}"]
    assert mac.asked == [VIEWER] and part.gaps().keys() == {f"setting {identifier}"}
    # And also when the folder has it
    results = list(part.restore([Item("setting com.example.none theme", 1, group="setting com.example.none")]))
    assert str(results[0].problem) == "the app isn't on this Mac" and mac.asked == [VIEWER]


def test_an_app_that_exports_its_settings_itself_isnt_saved_this_way(mac: Mac, folder: Path) -> None:
    mac.install("Viewer", VIEWER, {"theme": "dark"})
    mac.install("Editor", EDITOR, {"theme": "dark"})
    save(mac, folder)
    # What was saved before it had the commands goes. A page to download it from changes nothing
    choices = MachineFile(apps={VIEWER: App(save="x", restore="x"), EDITOR: App(download="https://example.com")})
    save(mac, folder, choices)
    assert (folder / "settings.toml").read_text() == f'["{EDITOR}"]\ntheme = "dark"\n'


def test_a_protected_app_stays_in_the_folder_and_is_a_gap(mac: Mac, folder: Path) -> None:
    mac.install("Viewer", VIEWER, {"theme": "dark", "tabs": True})
    mac.install("Editor", EDITOR, {"theme": "dark"})
    save(mac, folder)
    mac.set(EDITOR, {"theme": "light"})
    mac.protect(VIEWER)
    waits = save(mac, folder)
    assert waits.keys() == {f"setting {VIEWER} tabs", f"setting {VIEWER} theme"}
    assert set(waits.values()) == {"kitroll needs Full Disk Access to read it"}
    assert (folder / "settings.toml").read_text() == (
        f'["{EDITOR}"]\ntheme = "light"\n\n["{VIEWER}"]\ntabs = true\ntheme = "dark"\n'
    )
    assert gaps([look(mac, folder, {})], []).keys() == {f"setting {VIEWER}"}
    # Closing it wouldn't help
    mac.desktop.running.append(mac.applications / "Viewer.app")
    assert restore(mac, folder) == ([], waits)


def test_each_app_that_needs_full_disk_access_is_named_once(mac: Mac, folder: Path) -> None:
    mac.install("Viewer", VIEWER, {"theme": "dark", "tabs": True})
    mac.install("Editor", EDITOR, {"theme": "dark", "tabs": True})
    save(mac, folder)
    part = part_of(mac)
    items = part.load(folder)
    part.read()
    assert len(items) == 4 and part.protected(items) == []
    mac.protect(VIEWER)
    mac.protect_from_changes(EDITOR)
    # What can be read counts only for a restore that is about to set it
    part.read()
    assert part.protected([]) == [f"setting {VIEWER}"]
    assert part.protected(items) == [f"setting {EDITOR}", f"setting {VIEWER}"]


def test_an_app_whose_settings_cant_be_read_doesnt_stop_the_others(mac: Mac, monkeypatch: pytest.MonkeyPatch) -> None:
    mac.install("Viewer", VIEWER, {"theme": "dark"})
    mac.install("Editor", EDITOR, {"theme": "dark"})
    read = preferences.read

    def fails(runner: Mac, domain: str) -> dict[str, object]:
        if domain == VIEWER:
            raise KitrollError("plutil failed (exit 1)")
        return read(runner, domain)

    monkeypatch.setattr(preferences, "read", fails)
    part = part_of(mac)
    assert [item.group for item in part.read()] == [f"setting {EDITOR}"]
    assert part.gaps() == {f"setting {VIEWER}": "plutil failed (exit 1)"} and part.protected([]) == []
    monkeypatch.setattr(preferences, "read", read)
    assert len(part.read()) == 2 and part.gaps() == {}


# The gaps

NO_PLACE = "If the app can export them, add a pair of commands to kitroll.toml"


def cask(name: str, *places: str) -> Cask:
    return Cask(name.lower(), frozenset({name}), json.dumps({":trash": places}))


def test_an_app_without_settings_is_a_gap_with_the_places_that_are_there(mac: Mac) -> None:
    mac.install("Viewer", VIEWER, {"launchCount": 7})
    mac.install("Editor", EDITOR)
    mac.install("Player", "com.example.player")
    mac.install("Tool", "com.example.tool", {"theme": "dark"})
    for name in (".viewer", "Library/Application Support/Viewer 2", "Library/Application Support/Viewer 3"):
        (mac.home / name).mkdir(parents=True)
    casks = [cask("Viewer", "~/.gone", "~/.viewer", "~/Library/Application Support/Viewer*"), cask("Editor", "~/.gone")]
    part = part_of(mac, casks=casks)
    part.read()
    assert part.gaps() == {
        f"setting {EDITOR}": f"no settings of Editor found. {NO_PLACE}",
        "setting com.example.player": f"no settings of Player found. {NO_PLACE}",
        f"setting {VIEWER}": (
            "no settings of Viewer found. Look for a config file in ~/.viewer or "
            "~/Library/Application Support/Viewer 2 or ~/Library/Application Support/Viewer 3"
        ),
    }
    mac.set(VIEWER, {"theme": "dark"})
    part.read()
    assert f"setting {VIEWER}" not in part.gaps()


def test_no_more_than_three_places_are_named(mac: Mac) -> None:
    mac.install("Viewer", VIEWER)
    places = [f".viewer{number}" for number in range(5)]
    for place in places:
        (mac.home / place).touch()
    part = part_of(mac, casks=[cask("Viewer", *(f"~/{place}" for place in places))])
    part.read()
    assert part.gaps()[f"setting {VIEWER}"].endswith("file in ~/.viewer0 or ~/.viewer1 or ~/.viewer2")


def test_the_container_of_a_sandboxed_app_is_its_place_if_there_is_no_other(mac: Mac) -> None:
    mac.install("Viewer", VIEWER)
    mac.install("Editor", EDITOR)
    for identifier in (VIEWER, EDITOR):
        # Nothing may look into it, since macOS could ask on the screen
        (mac.home / "Library/Containers" / identifier).mkdir(parents=True, mode=0)
    (mac.home / ".viewer").mkdir()
    part = part_of(mac, casks=[cask("Viewer", "~/.viewer")])
    part.read()
    assert part.gaps() == {
        f"setting {EDITOR}": f"no settings of Editor found. Look for a config file in ~/Library/Containers/{EDITOR}",
        f"setting {VIEWER}": "no settings of Viewer found. Look for a config file in ~/.viewer",
    }


@pytest.mark.parametrize(
    ("file", "is_the_apps"),
    [
        ("Library/Application Support/Viewer/User/settings.json", True),
        (".viewerrc", True),
        (f"Library/Containers/{VIEWER}/Data/settings.json", True),
        ("Library/Application Support/Viewer Two/settings.json", False),
        (".zprofile", False),
    ],
)
def test_an_app_whose_config_file_is_listed_is_no_gap(file: str, is_the_apps: bool, mac: Mac) -> None:
    """Also if the file isn't on this Mac yet: that is a gap of its own."""
    mac.install("Viewer", VIEWER)
    casks = [cask("Viewer", "~/.viewer*", "~/Library/Application Support/Viewer")]
    part = part_of(mac, MachineFile(files=(file,)), casks)
    part.read()
    assert bool(part.gaps()) != is_the_apps


def test_an_app_that_the_folder_has_settings_of_is_no_gap(mac: Mac, folder: Path) -> None:
    """They are listed already, as waiting for a restore or as gone."""
    mac.install("Viewer", VIEWER, {"theme": "dark"})
    save(mac, folder)
    mac.set(VIEWER, {})
    for never_restored in (True, False):
        found = look(mac, folder, None if never_restored else {})
        assert [change.name for change in found.differences] == [f"setting {VIEWER} theme"] and found.part.gaps() == {}
    save(mac, folder)
    found = look(mac, folder, {})
    assert found.differences == () and found.part.gaps().keys() == {f"setting {VIEWER}"}


@pytest.mark.parametrize("error", [KitrollError("Homebrew has no list"), PermissionError(13, "Permission denied")])
def test_without_homebrews_data_the_gaps_have_no_places(error: Exception, mac: Mac) -> None:
    def fails() -> list[Cask]:
        raise error

    mac.install("Viewer", VIEWER)
    part = AppSettings(mac.home, mac, MachineFile(), fails)
    part.read()
    assert part.gaps() == {f"setting {VIEWER}": f"no settings of Viewer found. {NO_PLACE}"}


def test_homebrews_data_isnt_read_if_no_app_needs_it(mac: Mac) -> None:
    mac.install("Viewer", VIEWER, {"theme": "dark"})
    mac.install("Editor", EDITOR)
    part = AppSettings(mac.home, mac, MachineFile(apps={EDITOR: App(save="x", restore="x")}), lambda: pytest.fail())
    part.read()
    assert part.gaps() == {}


# The home folder


def test_a_path_in_the_home_folder_works_for_an_account_with_another_name(
    mac: Mac, folder: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mia, noa = Path("/Users/mia"), Path("/Users/noa")

    def settings(home: Path) -> dict[str, object]:
        return {
            "folder": f"{home}/Pictures",
            "home": str(home),
            "url": f"file://{home}/Pictures",
            "folders": [f"{home}/Music", "/Library"],
            "rules": {"deeper": [{"path": f"{home}/Music"}]},
            # These aren't a path in it
            "beside": f"{home}-old/Pictures",
            "command": f"open {home}/Pictures",
        }

    monkeypatch.setattr(preferences, "HOME", mia)
    mac.install("Viewer", VIEWER, settings(mia))
    save(mac, folder)
    saved = {item.name.rpartition(" ")[2]: item.value for item in part_of(mac).load(folder)}
    as_it_is = {"beside": "/Users/mia-old/Pictures", "command": "open /Users/mia/Pictures"}
    assert saved == settings(Path("~")) | as_it_is
    monkeypatch.setattr(preferences, "HOME", noa)
    other = Mac(tmp_path / "other", mac.applications)
    restore(other, folder)
    assert other.here(VIEWER) == settings(noa) | as_it_is
    assert look(other, folder).differences == ()


def test_the_option_key_in_a_shortcut_isnt_the_home_folder(mac: Mac, folder: Path) -> None:
    shortcuts = {"NSUserKeyEquivalents": {"Comment": "~/", "Zoom": "~"}}
    mac.install("Viewer", VIEWER, shortcuts)
    save(mac, folder)
    mac.set(VIEWER, {})
    assert restore(mac, folder) == ([], {}) and mac.here(VIEWER) == shortcuts


# Restore


@pytest.fixture
def lost(mac: Mac, folder: Path) -> Mac:
    """A Mac whose folder has settings of two apps that this Mac no longer has. It has some of its own."""
    for name, identifier in (("Viewer", VIEWER), ("Editor", EDITOR)):
        mac.install(name, identifier, {"theme": "dark", "tabs": True})
    save(mac, folder)
    for identifier in (VIEWER, EDITOR):
        mac.set(identifier, {"theme": "light", "launchCount": 7})
    mac.asked.clear()
    return mac


DONE = {"theme": "dark", "tabs": True, "launchCount": 7}


def test_a_restore_sets_what_differs(lost: Mac, folder: Path) -> None:
    assert restore(lost, folder) == ([], {})
    assert lost.here(VIEWER) == lost.here(EDITOR) == DONE
    assert sorted(lost.written) == [EDITOR, VIEWER]  # all of an app in one go
    assert look(lost, folder).differences == ()


def test_an_app_that_runs_is_named_and_its_settings_wait(lost: Mac, folder: Path) -> None:
    """It would write what it has in its memory over them. The other one, which doesn't run, gets its own."""
    viewer = lost.applications / "Viewer.app"
    lost.desktop.running += [viewer, viewer]
    said, failed = restore(lost, folder)
    assert said == ["Viewer is running"]
    why = "Viewer is running: close it, and restore again"
    assert failed == {f"setting {VIEWER} tabs": why, f"setting {VIEWER} theme": why}
    assert lost.written == [EDITOR] and lost.here(EDITOR) == DONE


def test_an_app_that_is_closed_after_it_was_named_gets_its_settings(lost: Mac, folder: Path) -> None:
    lost.desktop.running.append(lost.applications / "Viewer.app")
    assert restore(lost, folder, lost.desktop.running.clear) == (["Viewer is running"], {})
    assert lost.here(VIEWER) == lost.here(EDITOR) == DONE


def test_an_app_that_was_started_since_waits(lost: Mac, folder: Path) -> None:
    said, failed = restore(lost, folder, lambda: lost.desktop.running.append(lost.applications / "Viewer.app"))
    assert said == [] and failed.keys() == {f"setting {VIEWER} tabs", f"setting {VIEWER} theme"}
    assert lost.written == [EDITOR]


def test_an_app_with_nothing_to_set_isnt_named(lost: Mac, folder: Path) -> None:
    lost.set(VIEWER, {"theme": "dark", "tabs": True})
    lost.desktop.running.append(lost.applications / "Viewer.app")
    assert restore(lost, folder) == ([], {}) and lost.written == [EDITOR]


def test_the_app_that_kitroll_runs_in_needs_another_way(
    lost: Mac, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(STARTED_BY, VIEWER)
    lost.desktop.running += [lost.applications / f"{name}.app" for name in ("Viewer", "Editor")]
    said, failed = restore(lost, folder)
    way = "Viewer is running, and kitroll runs in it: close it, and run kitroll in another terminal or over SSH"
    assert said == ["Editor is running", way] and lost.written == []
    assert failed[f"setting {VIEWER} tabs"] == way and failed[f"setting {EDITOR} tabs"].endswith("restore again")


def test_an_app_is_a_step_only_while_it_runs(lost: Mac, folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Whatever the reason was when a restore came to it."""
    found = look(lost, folder)
    waits = [(change.saved, "the app isn't on this Mac") for change in found.differences if change.saved]
    settings = [item.name for item, _ in waits if item.group == f"setting {VIEWER}"]
    assert settings and len(settings) < len(waits) and found.part.to_do(waits) == {}
    lost.desktop.running.append(lost.applications / "Viewer.app")
    close = Step("close Viewer", "with Quit in its menu, so that a restore can set its settings", then_restore=True)
    assert found.part.to_do(waits) == dict.fromkeys(settings, close)
    # Closing the one that kitroll runs in would stop kitroll
    monkeypatch.setenv(STARTED_BY, VIEWER)
    (step,) = set(found.part.to_do(waits).values())
    assert step.text == "close Viewer and run kitroll in another terminal or over SSH, since kitroll runs in it"
    lost.desktop.fails = True
    assert found.part.to_do(waits) == {}


def test_an_app_that_isnt_installed_waits(lost: Mac, folder: Path) -> None:
    (lost.applications / "Viewer.app").rename(lost.applications / "Viewer")
    _, failed = restore(lost, folder)
    assert failed == dict.fromkeys((f"setting {VIEWER} tabs", f"setting {VIEWER} theme"), "the app isn't on this Mac")
    assert VIEWER not in lost.asked and lost.here(EDITOR) == DONE


def test_nothing_is_set_if_kitroll_cant_tell_what_runs(lost: Mac, folder: Path) -> None:
    lost.desktop.fails = True
    said, failed = restore(lost, folder)
    assert said == [] and len(failed) == 4 and lost.written == []
    assert set(failed.values()) == {"kitroll can't tell which apps are running: osascript failed (exit 1)"}


def test_what_macos_doesnt_keep_fails_without_its_value_and_the_others_go_on(mac: Mac, folder: Path) -> None:
    mac.install("Broken", "com.example.broken", {"theme": "made-up-value"})
    mac.install("Viewer", VIEWER, {"theme": "made-up-value"})
    save(mac, folder)
    mac.set("com.example.broken", {})
    mac.set(VIEWER, {})
    _, failed = restore(mac, folder)
    assert failed.keys() == {"setting com.example.broken theme"} and mac.here(VIEWER) == {"theme": "made-up-value"}
    assert "macOS didn't keep" in str(failed) and "made-up-value" not in str(failed)


# No app is known by name


def test_no_app_that_the_docs_name_is_in_the_code() -> None:
    """kitroll works for any app, so support for one never needs a change to its code."""
    page = (ROOT / "docs/app-settings.md").read_text(encoding="utf-8")
    apps = re.findall(r"^\| ([^|`]+) \| `([\w.-]+\.[\w.-]+)` \|", page, flags=re.MULTILINE)
    assert len(apps) >= 5, "the table with an app and its identifier in each row"
    code = "\n".join(path.read_text(encoding="utf-8") for path in (ROOT / "src/kitroll").glob("*.*"))
    known = {word for app in apps for word in app if re.search(rf"\b{re.escape(word)}\b", code, flags=re.IGNORECASE)}
    assert not known
