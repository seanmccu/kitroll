"""The settings of apps that aren't Apple's: which are saved, what is in a Mac's folder, and what an apply sets, quits
and starts. All apps are made up, and defaults and the apps that run are stand-ins."""

import re
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime
from pathlib import Path

import desktop
import pytest
from bundles import install
from defaults import Defaults
from desktop import SHELL, Desktop

from kitroll import preferences, running
from kitroll.app_settings import AppSettings
from kitroll.compare import Comparison, compare, gaps, still_waiting, store
from kitroll.errors import KitrollError
from kitroll.machine_file import App, MachineFile
from kitroll.parts import Item, Result
from kitroll.runner import Completed

ROOT = Path(__file__).resolve().parents[1]
VIEWER, EDITOR = "com.example.viewer", "com.example.editor"


class Mac(Defaults):
    """A Mac with apps in /Applications, some of which run."""

    def __init__(self, home: Path, applications: Path) -> None:
        super().__init__(home)
        self.applications, self.desktop = applications, Desktop()
        self.asked: list[str] = []  # each domain that was read or written
        self.closed_at_write: list[bool] = []  # whether no app ran, each time that something was written
        self.writes_as_it_quits: dict[str, object] = {}  # what every app that is quit sets again, from its memory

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
        if args[0] in desktop.PROGRAMS:
            before = {copy.identifier for copy in self.desktop.copies}
            done = self.desktop.run(args, input=input, timeout=timeout, check=check)
            if input.decode() == running.QUIT:
                for identifier in before:
                    self.set(identifier, self.here(identifier) | self.writes_as_it_quits)
            return done
        if args[0] == "defaults":
            self.asked.append(args[2])
            if args[1] == "import":
                self.closed_at_write.append(self.desktop.running == [])
        return super().run(args, input=input, check=check)


@pytest.fixture
def mac(tmp_path: Path, applications: Path, monkeypatch: pytest.MonkeyPatch) -> Mac:
    mac = Mac(tmp_path, applications)
    monkeypatch.setattr(running, "time", mac.desktop)
    monkeypatch.delenv(running.STARTED_BY, raising=False)  # this may run in an app
    return mac


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    path = tmp_path / "desktop"
    path.mkdir()
    return path


def look(
    mac: Mac, folder: Path, waiting: Mapping[str, str] | None = None, choices: MachineFile | None = None
) -> Comparison:
    (found,) = compare([AppSettings(mac, choices or MachineFile())], folder, [], waiting)
    return found


def save(mac: Mac, folder: Path, choices: MachineFile | None = None) -> dict[str, str]:
    """Save this Mac to its folder, and return what waits."""
    found = [look(mac, folder, {}, choices)]
    store(found, folder)
    return still_waiting(found)


def apply(mac: Mac, folder: Path, *, told: bool = True) -> tuple[list[str], dict[str, str]]:
    """Apply the folder, and return what the user was told of it first, and why each item that failed did."""
    found = look(mac, folder)
    items = [change.saved for change in found.differences if change.saved]
    said = list(found.part.interrupts(items)) if told else []
    results = list(found.part.apply(items))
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
    assert again.differences == () and again.part.gaps() == {}

    log = logged()
    assert "com.example.viewer: licenseKey isn't saved: may be private\n" in log
    assert "com.example.viewer: lastOpened isn't saved: the app's own state\n" in log
    assert "com.example.editor: launchCount isn't saved: the app's own state\n" in log
    assert "made-up" not in log and "mia@" not in log


def test_every_setting_has_a_name_and_an_app_is_only_taken_as_a_whole(mac: Mac) -> None:
    mac.install("Viewer", VIEWER, {"zoom level": 1.5, "tabs": False})
    items = AppSettings(mac, MachineFile()).read()
    assert sorted(items, key=lambda item: item.name, reverse=True) == [
        Item(f"setting {VIEWER} zoom level", 1.5, "1.5", f"setting {VIEWER}", whole=True),
        Item(f"setting {VIEWER} tabs", False, "off", f"setting {VIEWER}", whole=True),
    ]


@pytest.mark.parametrize("value", ["a long text " * 6, "two\nlines", "\x1b[2J", ["a"], {"a": 1}])
def test_a_value_that_doesnt_fit_on_a_line_isnt_shown(value: object, mac: Mac) -> None:
    mac.install("Viewer", VIEWER, {"theme": value})
    (item,) = AppSettings(mac, MachineFile()).read()
    assert item.value == value and item.shown == ""


def test_apples_apps_are_left_to_the_macos_settings_and_an_app_is_read_once(mac: Mac, applications: Path) -> None:
    mac.install("Pages", "com.apple.Pages", {"theme": "dark"})
    mac.install("Global", "NSGlobalDomain", {"theme": "dark"})
    mac.install("Viewer", VIEWER, {"theme": "dark"})
    install(applications / "Old", "Viewer", VIEWER)
    install(applications, "Nothing", 7)
    part = AppSettings(mac, MachineFile())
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
    part = AppSettings(mac, MachineFile())
    assert [item.group for item in part.read()] == [f"setting {VIEWER}"]
    assert mac.asked == [VIEWER] and part.gaps().keys() == {f"setting {identifier}"}
    # And also when the folder has it
    results = list(part.apply([Item("setting com.example.none theme", 1, group="setting com.example.none")]))
    assert str(results[0].problem) == "the app isn't on this Mac" and mac.asked == [VIEWER]


def test_an_app_that_exports_its_settings_itself_isnt_saved_this_way(mac: Mac, folder: Path) -> None:
    mac.install("Viewer", VIEWER, {"theme": "dark"})
    mac.install("Editor", EDITOR, {"theme": "dark"})
    save(mac, folder)
    # What was saved before it had the commands goes. A page to download it from changes nothing
    choices = MachineFile(apps={VIEWER: App(save="x", apply="x"), EDITOR: App(download="https://example.com")})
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
    assert all("Full Disk Access" in why for why in waits.values())
    assert (folder / "settings.toml").read_text() == (
        f'["{EDITOR}"]\ntheme = "light"\n\n["{VIEWER}"]\ntabs = true\ntheme = "dark"\n'
    )
    assert gaps([look(mac, folder, {})], []).keys() == {f"setting {VIEWER}"}
    # An apply quits nothing for it
    mac.desktop.start(mac.applications / "Viewer.app")
    said, failed = apply(mac, folder)
    assert said == [] and failed.keys() == waits.keys() and mac.desktop.started == []


def test_an_app_whose_settings_cant_be_read_doesnt_stop_the_others(mac: Mac, monkeypatch: pytest.MonkeyPatch) -> None:
    mac.install("Viewer", VIEWER, {"theme": "dark"})
    mac.install("Editor", EDITOR, {"theme": "dark"})
    read = preferences.read

    def fails(runner: Mac, domain: str) -> dict[str, object]:
        if domain == VIEWER:
            raise KitrollError("plutil failed (exit 1)")
        return read(runner, domain)

    monkeypatch.setattr(preferences, "read", fails)
    part = AppSettings(mac, MachineFile())
    assert [item.group for item in part.read()] == [f"setting {EDITOR}"]
    assert part.gaps() == {f"setting {VIEWER}": "plutil failed (exit 1)"}
    monkeypatch.setattr(preferences, "read", read)
    assert len(part.read()) == 2 and part.gaps() == {}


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
    saved = {item.name.rpartition(" ")[2]: item.value for item in AppSettings(mac, MachineFile()).load(folder)}
    as_it_is = {"beside": "/Users/mia-old/Pictures", "command": "open /Users/mia/Pictures"}
    assert saved == settings(Path("~")) | as_it_is
    monkeypatch.setattr(preferences, "HOME", noa)
    other = Mac(tmp_path / "other", mac.applications)
    apply(other, folder)
    assert other.here(VIEWER) == settings(noa) | as_it_is
    assert look(other, folder).differences == ()


def test_the_option_key_in_a_shortcut_isnt_the_home_folder(mac: Mac, folder: Path) -> None:
    shortcuts = {"NSUserKeyEquivalents": {"Comment": "~/", "Zoom": "~"}}
    mac.install("Viewer", VIEWER, shortcuts)
    save(mac, folder)
    mac.set(VIEWER, {})
    assert apply(mac, folder) == ([], {}) and mac.here(VIEWER) == shortcuts


# Apply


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


def test_an_apply_sets_what_differs_and_starts_no_app(lost: Mac, folder: Path) -> None:
    assert apply(lost, folder) == ([], {})
    assert lost.here(VIEWER) == lost.here(EDITOR) == DONE
    assert len(lost.closed_at_write) == 2 and lost.desktop.started == []  # all of an app in one go
    assert look(lost, folder).differences == ()


def test_an_app_that_runs_is_named_quit_and_started_again(lost: Mac, folder: Path) -> None:
    """What it still has in its memory, and writes as it quits, doesn't count."""
    viewer = lost.applications / "Viewer.app"
    lost.desktop.start(viewer)
    lost.writes_as_it_quits = {"theme": "light", "tabs": False}
    said, failed = apply(lost, folder)
    assert said == ["Viewer: quits while its settings are set, and is started again"] and failed == {}
    assert lost.here(VIEWER) == lost.here(EDITOR) == DONE
    assert lost.closed_at_write == [True, False] or lost.closed_at_write == [False, True]
    assert lost.desktop.running == [viewer] and lost.desktop.started == [viewer]
    assert look(lost, folder).differences == ()


def test_an_app_with_nothing_to_set_isnt_named_or_quit(lost: Mac, folder: Path) -> None:
    lost.set(VIEWER, {"theme": "dark", "tabs": True})
    lost.desktop.start(lost.applications / "Viewer.app")
    assert apply(lost, folder) == ([], {}) and lost.desktop.started == []
    # Also if it got them after the question
    lost.set(VIEWER, {})
    found = look(lost, folder)
    items = [change.saved for change in found.differences if change.saved]
    assert len(found.part.interrupts(items)) == 1
    lost.set(VIEWER, {"theme": "dark", "tabs": True})
    assert not any(result.problem for result in found.part.apply(items)) and lost.desktop.started == []


def test_an_app_that_wasnt_named_waits(lost: Mac, folder: Path) -> None:
    """It was started since, or nobody was asked at all."""
    lost.desktop.start(lost.applications / "Viewer.app")
    said, failed = apply(lost, folder, told=False)
    why = "Viewer is running, and wasn't yet when kitroll listed the apps that it quits. Run kitroll again"
    assert failed == {f"setting {VIEWER} tabs": why, f"setting {VIEWER} theme": why}
    assert lost.here(VIEWER)["theme"] == "light" and lost.here(EDITOR) == DONE and lost.desktop.started == []


@pytest.mark.parametrize("asked", [EDITOR, "nothing"])
def test_only_the_last_question_counts(asked: str, lost: Mac, folder: Path) -> None:
    lost.desktop.start(lost.applications / "Viewer.app")
    found = look(lost, folder)
    items = [change.saved for change in found.differences if change.saved]
    found.part.interrupts(items)
    assert found.part.interrupts([item for item in items if asked in item.name]) == []
    assert {result.name for result in found.part.apply(items) if result.problem} == {
        f"setting {VIEWER} tabs",
        f"setting {VIEWER} theme",
    }


@pytest.mark.parametrize("twice", [False, True])
def test_the_app_that_kitroll_runs_in_waits_and_that_is_said_first(twice: bool, lost: Mac, folder: Path) -> None:
    viewer = lost.applications / "Viewer.app"
    around = lost.desktop.start(viewer).process
    lost.desktop.processes |= {SHELL: (around, "-zsh")}
    if twice:
        lost.desktop.start(install(lost.applications / "Old", "Viewer", VIEWER))
    said, failed = apply(lost, folder)
    assert said == [
        "Viewer: kitroll runs in it, so its settings wait. To set them, run kitroll in another terminal, or over SSH"
    ]
    assert failed.keys() == {f"setting {VIEWER} tabs", f"setting {VIEWER} theme"}
    assert all(why.startswith("kitroll runs in Viewer") for why in failed.values())
    assert lost.here(EDITOR) == DONE and lost.desktop.started == []


def test_an_app_that_isnt_installed_waits(lost: Mac, folder: Path) -> None:
    (lost.applications / "Viewer.app").rename(lost.applications / "Viewer")
    _, failed = apply(lost, folder)
    assert failed == dict.fromkeys((f"setting {VIEWER} tabs", f"setting {VIEWER} theme"), "the app isn't on this Mac")
    assert VIEWER not in lost.asked and lost.here(EDITOR) == DONE


def test_no_app_is_quit_if_nothing_says_which_run(lost: Mac, folder: Path) -> None:
    lost.desktop.start(lost.applications / "Viewer.app")
    lost.desktop.breaks_after_quit = True
    lost.desktop.run(["osascript", "-l", "JavaScript", "-", "1"], input=running.QUIT.encode(), timeout=1)
    assert look(lost, folder).part.interrupts([]) == []  # it matters only if there is something to set
    (said,), failed = apply(lost, folder)
    assert said.startswith(
        "kitroll can't tell which apps are running, so the settings of those that are will wait: osa"
    )
    assert len(failed) == 4 and set(failed.values()) == {"osascript failed (exit 1)"}
    assert lost.closed_at_write == [] and lost.here(VIEWER)["theme"] == "light"


def test_an_app_that_cant_be_started_again_is_said_with_how_to_do_it(lost: Mac, folder: Path) -> None:
    viewer = lost.applications / "Viewer.app"
    lost.desktop.start(viewer)
    lost.desktop.refuses[viewer] = 1000
    _, failed = apply(lost, folder)
    assert failed.keys() == {f"setting {VIEWER} tabs", f"setting {VIEWER} theme"}
    assert all(why.endswith(f"Start it with: open {viewer}") for why in failed.values())
    # Its settings are there, so nothing waits any more
    assert lost.here(VIEWER) == DONE and look(lost, folder).waiting == {}


def test_nothing_is_said_of_an_app_before_it_runs_again(lost: Mac, folder: Path) -> None:
    """Whoever reads the results can stop at any of them, such as after Ctrl+C."""
    viewer = lost.applications / "Viewer.app"
    lost.desktop.start(viewer)
    found = look(lost, folder)
    items = [change.saved for change in found.differences if change.saved and VIEWER in change.name]
    found.part.interrupts(items)
    first = next(iter(found.part.apply(items)))
    assert first == Result(f"setting {VIEWER} tabs") and lost.desktop.running == [viewer]


def test_what_macos_doesnt_keep_fails_without_its_value_and_the_others_go_on(mac: Mac, folder: Path) -> None:
    mac.install("Broken", "com.example.broken", {"theme": "made-up-value"})
    mac.install("Viewer", VIEWER, {"theme": "made-up-value"})
    save(mac, folder)
    mac.set("com.example.broken", {})
    mac.set(VIEWER, {})
    _, failed = apply(mac, folder)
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
