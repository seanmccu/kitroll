"""What somebody allowed the apps on a Mac: what counts as allowed, what is in the checklist, and what a person gets to
do. With a made-up record and made-up output, so that nothing of this Mac's is read."""

import sqlite3
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from bundles import install
from privacy import COLUMNS, LIMITED, REFUSED, UNKNOWN, Privacy, extension, listing
from shelf import keep_nothing
from system import EXTENSIONS, System

from kitroll import permissions, waiting
from kitroll.compare import compare, gaps, protected, restore, still_waiting, store
from kitroll.errors import KitrollError
from kitroll.parts import Result, Step, pane
from kitroll.permissions import PANES, Permissions

VIEWER, EDITOR, TUNNEL = "com.example.viewer", "com.example.editor", "com.example.tunnel.network"
ACCESSIBILITY, FILES, INPUT, SCREEN = (
    PANES[name].known_as for name in ("accessibility", "full_disk_access", "input_monitoring", "screen_recording")
)
SAVED = """\
[accessibility]
"com.example.editor" = "Editor"
"com.example.viewer" = "Viewer"

[full_disk_access]
"com.example.viewer" = "Viewer"

[network_extension]
"com.example.tunnel.network" = "Tunnel"
"""
TUNNELS = f"extension network_extension {TUNNEL}"


class Mac(Privacy):
    """All that kitroll reads of what somebody allowed."""

    def __init__(self, home: Path) -> None:
        super().__init__(home)
        self.system = System(home)

    def lists(self, printed: str) -> None:
        """What macOS prints about system extensions."""
        self.system.set(EXTENSIONS, printed)

    def part(self) -> Permissions:
        return Permissions(self.system)


@pytest.fixture
def mac(tmp_path: Path, applications: Path, monkeypatch: pytest.MonkeyPatch) -> Mac:
    """Two apps with permissions, and one with an extension."""
    install(applications, "Viewer", VIEWER)
    install(applications, "Editor", EDITOR)
    add_extension(install(applications, "Tunnel", "com.example.tunnel"), TUNNEL)
    mac = Mac(tmp_path)
    monkeypatch.setattr(permissions, "RECORD", mac.record)
    mac.allow(ACCESSIBILITY, VIEWER)
    mac.allow(ACCESSIBILITY, EDITOR)
    mac.allow(FILES, VIEWER)
    mac.lists(listing(network_extension=[extension(TUNNEL)]))
    return mac


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    (tmp_path / "desktop").mkdir()
    return tmp_path / "desktop"


def add_extension(app: Path, identifier: str) -> None:
    (app / permissions.INSIDE / f"{identifier}.systemextension").mkdir(parents=True)


def names(mac: Mac) -> list[str]:
    return sorted(item.name for item in mac.part().read())


def save(mac: Mac, folder: Path) -> str:
    """What a save leaves in the checklist."""
    store(compare([mac.part()], folder, [], {}), folder)
    checklist = folder / "checklist.toml"
    return checklist.read_text() if checklist.exists() else ""


def test_a_save_puts_them_in_the_checklist_and_a_second_one_finds_nothing(mac: Mac, folder: Path) -> None:
    others = '[download]\n"com.example.player" = "Player"  # a comment\n'
    (folder / "checklist.toml").write_text(f"{others}\n[system]\nremote_login = true\n")
    one, two, three = SAVED.split("\n\n")
    assert save(mac, folder) == "\n\n".join(
        [one, others.strip(), two, three.strip(), "[system]\nremote_login = true\n"]
    )
    (comparison,) = compare([mac.part()], folder, [], {})
    assert comparison.differences == ()
    mac.part().store(folder, [])
    assert (folder / "checklist.toml").read_text() == f"{others}\n[system]\nremote_login = true\n"


def test_the_checklist_goes_when_nothing_is_left(mac: Mac, folder: Path) -> None:
    assert mac.part().load(folder) == []
    assert save(mac, folder) == SAVED
    mac.change("UPDATE access SET auth_value = 0")
    mac.lists(listing())
    save(mac, folder)
    assert not (folder / "checklist.toml").exists()


def test_what_was_refused_is_never_saved(mac: Mac, folder: Path) -> None:
    mac.allow(SCREEN, EDITOR, REFUSED)
    mac.allow(ACCESSIBILITY, EDITOR, REFUSED)
    assert names(mac) == [
        TUNNELS,
        f"permission accessibility {VIEWER}",
        f"permission full_disk_access {VIEWER}",
    ]
    assert mac.part().gaps() == {}


def test_one_that_is_taken_back_leaves_the_folder(mac: Mac, folder: Path) -> None:
    save(mac, folder)
    mac.allow(ACCESSIBILITY, EDITOR, REFUSED)
    mac.change("DELETE FROM access WHERE service = ?", FILES)
    assert "Editor" not in (text := save(mac, folder)) and "full_disk_access" not in text


@pytest.mark.parametrize("value", [UNKNOWN, LIMITED, 5])
def test_one_that_is_neither_allowed_nor_refused_isnt_saved_and_stays_if_it_was(
    value: int, mac: Mac, folder: Path
) -> None:
    mac.allow(ACCESSIBILITY, EDITOR, value)
    assert f"permission accessibility {EDITOR}" not in names(mac)
    assert mac.part().gaps() == {}
    mac.allow(ACCESSIBILITY, EDITOR)
    save(mac, folder)
    mac.allow(ACCESSIBILITY, EDITOR, value)
    assert save(mac, folder) == SAVED


def test_an_app_that_is_gone_is_never_saved_or_listed(
    mac: Mac, folder: Path, applications: Path, logged: Callable[[], str]
) -> None:
    save(mac, folder)
    (applications / "Editor.app").rename(applications / "Editor.old")
    (applications / "Tunnel.app").rename(applications / "Tunnel.old")
    part = mac.part()
    assert sorted(item.name for item in part.read()) == [
        f"permission accessibility {VIEWER}",
        f"permission full_disk_access {VIEWER}",
    ]
    assert part.gaps() == {}
    assert f"permission accessibility {EDITOR} isn't saved: the app isn't here" in logged()
    assert f"{TUNNELS} isn't saved: no app here has it" in logged()
    assert "Editor" not in (text := save(mac, folder)) and "Tunnel" not in text


def test_only_four_permissions_are_read(mac: Mac) -> None:
    before = names(mac)
    mac.allow("kTCCServiceMicrophone", VIEWER)
    assert names(mac) == before
    mac.allow(INPUT, VIEWER)
    mac.allow(SCREEN, VIEWER)
    assert set(names(mac)) - set(before) == {
        f"permission input_monitoring {VIEWER}",
        f"permission screen_recording {VIEWER}",
    }


def test_programs_and_apples_own_apps_are_left_out(
    mac: Mac, tmp_path: Path, applications: Path, logged: Callable[[], str]
) -> None:
    """Such as the helper of SSH, which has Full Disk Access if that is on for Remote Login."""
    before = names(mac)
    install(applications, "Maps", "com.apple.example")
    mac.allow(SCREEN, "com.apple.example")
    mac.allow(FILES, "/usr/libexec/example", client_type=1)
    mac.allow(FILES, f"{tmp_path}/bin/tool", client_type=1)
    mac.allow(INPUT, "/usr/libexec/refused", REFUSED, client_type=1)
    part = mac.part()
    assert sorted(item.name for item in part.read()) == before
    assert part.gaps() == {}
    lines = logged()
    assert "permission screen_recording com.apple.example isn't saved: the app is Apple's" in lines
    program = "isn't saved: it is for a program and not an app"
    assert f"permission full_disk_access /usr/libexec/example {program}" in lines
    assert f"permission full_disk_access ~/bin/tool {program}" in lines
    assert "refused" not in lines


def test_without_full_disk_access_permissions_wait_and_extensions_still_count(mac: Mac, folder: Path) -> None:
    save(mac, folder)
    mac.lists(listing())
    mac.protect()
    part = mac.part()
    comparisons = compare([part], folder, [], {})
    assert comparisons[0].problem is None
    reason = "kitroll needs Full Disk Access to read which ones were allowed"
    assert still_waiting(comparisons) == {
        f"permission accessibility {EDITOR}": reason,
        f"permission accessibility {VIEWER}": reason,
        f"permission full_disk_access {VIEWER}": reason,
    }
    assert protected(comparisons, ()) == ["permission"]
    assert gaps(comparisons, []) == {"permission": reason}
    store(comparisons, folder)
    assert (folder / "checklist.toml").read_text() == SAVED.replace(
        '\n[network_extension]\n"com.example.tunnel.network" = "Tunnel"\n', ""
    )
    mac.unprotect()
    assert part.read() and part.protected([]) == [] and part.gaps() == {}


def test_skip_takes_all_permissions_at_once(mac: Mac, folder: Path) -> None:
    """Also the message about Full Disk Access, for somebody who doesn't want to give it."""
    save(mac, folder)
    mac.protect()
    comparisons = compare([mac.part()], folder, ["permission"], {})
    assert protected(comparisons, ()) == [] and gaps(comparisons, ["permission"]) == {}
    store(comparisons, folder)
    assert (folder / "checklist.toml").read_text() == f'[network_extension]\n"{TUNNEL}" = "Tunnel"\n'


def test_the_record_is_opened_only_if_it_can_be_read_and_never_to_change_it(
    mac: Mac, monkeypatch: pytest.MonkeyPatch
) -> None:
    connect, opened = sqlite3.connect, []

    def watched(*args: Any, **options: Any) -> sqlite3.Connection:
        opened.append(args)
        record: sqlite3.Connection = connect(*args, **options)
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            record.execute("DELETE FROM access")
        return record

    monkeypatch.setattr(sqlite3, "connect", watched)
    before = mac.record.read_bytes()
    assert names(mac) and len(opened) == 1
    assert mac.record.read_bytes() == before
    mac.protect()
    assert names(mac) and len(opened) == 1


@pytest.mark.parametrize(
    ("statement", "error"),
    [
        ("ALTER TABLE access RENAME TO allowed", "kitroll can't read macOS's record of permissions"),
        ("ALTER TABLE access RENAME COLUMN auth_value TO state", "kitroll can't read macOS's record of permissions"),
        ("UPDATE access SET client_type = 2", "kitroll doesn't understand macOS's record of permissions"),
        # What reads it has Full Disk Access, so a record without any can't be all there is
        ("UPDATE access SET service = 'new.' || service", "kitroll doesn't understand macOS's record of permissions"),
        ("DELETE FROM access", "kitroll doesn't understand macOS's record of permissions"),
    ],
)
def test_a_record_that_looks_different_is_an_error_and_not_nothing(
    statement: str, error: str, mac: Mac, folder: Path
) -> None:
    save(mac, folder)
    mac.change(statement)
    (comparison,) = compare([mac.part()], folder, [], {})
    assert str(comparison.problem) == error
    store([comparison], folder)
    assert (folder / "checklist.toml").read_text() == SAVED


def test_a_record_that_is_no_database_is_an_error_too(mac: Mac) -> None:
    mac.record.write_bytes(b"secret" * 1000)
    with pytest.raises(KitrollError, match="^kitroll can't read macOS's record of permissions$"):
        mac.part().read()


def test_an_extension_counts_once_and_only_while_it_is_on(mac: Mac) -> None:
    old = extension(TUNNEL, "terminated waiting to uninstall on reboot", "1.1/2")
    mac.lists(listing(network_extension=[old, extension(TUNNEL)]))
    assert [name for name in names(mac) if name.startswith("extension")] == [TUNNELS]
    mac.lists(listing(network_extension=[old]))
    assert [name for name in names(mac) if name.startswith("extension")] == []


@pytest.mark.parametrize(
    ("state", "stays"),
    [
        ("activated waiting for user", False),
        ("activated disabled", False),
        ("uninstalling", False),
        ("activated waiting to upgrade on reboot", True),
        ("activated enabling", True),
        ("a state of a new macOS", True),
    ],
)
def test_an_extension_that_isnt_on_isnt_saved_and_stays_if_that_can_change_by_itself(
    state: str, stays: bool, mac: Mac, folder: Path
) -> None:
    save(mac, folder)
    mac.lists(listing(network_extension=[extension(TUNNEL, state)]))
    assert TUNNELS not in names(mac)
    assert ("Tunnel" in save(mac, folder)) is stays


def test_an_extension_that_waits_for_the_user_is_never_on(mac: Mac) -> None:
    line = extension(TUNNEL, "activated waiting for user")
    mac.lists(listing(network_extension=[f"*{line}"]))
    assert TUNNELS not in names(mac)


def test_each_kind_of_extension_has_its_own_table(mac: Mac, applications: Path) -> None:
    kinds = {
        "cmio": "camera_extension",
        "driver_extension": "driver_extension",
        "endpoint_security": "endpoint_security",
        "network_extension": "network_extension",
    }
    for kind in kinds:
        add_extension(applications / "Tunnel.app", f"com.example.{kind}")
    mac.lists(listing(**{kind: [extension(f"com.example.{kind}")] for kind in kinds}))
    assert [name for name in names(mac) if name.startswith("extension")] == [
        f"extension {table} com.example.{kind}" for kind, table in kinds.items()
    ]


GOOD = listing(network_extension=[extension(TUNNEL)])


@pytest.mark.parametrize(
    "printed",
    [
        "",
        "Something else\n",
        GOOD.replace("1 extension(s)", "2 extension(s)"),
        GOOD.replace("1 extension(s)\n", ""),
        GOOD.replace(COLUMNS, COLUMNS.replace("enabled\tactive", "active\tenabled")),
        GOOD.replace("system_extension.network_extension", "system_extension.new"),
        GOOD.replace("--- com", "com"),
        GOOD.replace("\tABCDE12345", ""),
        GOOD.replace(" (1.2/3)", ""),
        GOOD.replace("*\t*", "yes\tyes"),
        GOOD.replace("[activated enabled]", "activated enabled"),
    ],
)
def test_output_that_looks_different_is_an_error_and_not_nothing(printed: str, mac: Mac, folder: Path) -> None:
    """Or a save would take it out of the folder. The error shows the output, and the log doesn't."""
    save(mac, folder)
    mac.lists(printed)
    (comparison,) = compare([mac.part()], folder, [], {})
    problem = comparison.problem
    assert str(problem) == "kitroll doesn't understand what systemextensionsctl printed"
    assert problem and problem.unlogged == f":\n{printed.strip()}"
    store([comparison], folder)
    assert (folder / "checklist.toml").read_text() == SAVED


def test_on_a_mac_that_differs_it_waits_for_a_person(mac: Mac, folder: Path, tmp_path: Path) -> None:
    part, left, results = mac.part(), tmp_path / "waiting.json", list[Result]()
    save(mac, folder)
    mac.allow(ACCESSIBILITY, VIEWER, REFUSED)
    mac.lists(listing())
    restore(compare([part], folder, [], None), left, keep_nothing, results.append)
    assert results == [] and list(part.restore([])) == []  # kitroll doesn't do these
    assert waiting.read(left) == {
        TUNNELS: (
            "allow the extension in System Settings > General > Login Items & Extensions > Network Extensions for "
            "Tunnel. Open the app first: its extension is in the list only after the app has asked for it"
        ),
        f"permission accessibility {VIEWER}": (
            "allow Accessibility (or Device Control and Data Access) in System Settings > Privacy & Security for Viewer"
        ),
    }
    mac.allow(ACCESSIBILITY, VIEWER)
    mac.lists(GOOD)
    assert still_waiting(compare([part], folder, [], waiting.read(left))) == {}


def test_a_new_name_of_an_app_is_no_difference(mac: Mac, folder: Path, applications: Path) -> None:
    save(mac, folder)
    (applications / "Viewer.app").rename(applications / "Viewer 2.app")
    assert compare([mac.part()], folder, [], {})[0].differences == ()


@pytest.mark.parametrize(
    "text", ['accessibility = "secret"', "[network_extension]\na = 1", "[full_disk_access]\na = true"]
)
def test_a_checklist_that_was_changed_by_hand_is_an_error(text: str, mac: Mac, folder: Path) -> None:
    (folder / "checklist.toml").write_text(text)
    with pytest.raises(KitrollError, match="must be a table with a name for each identifier") as raised:
        mac.part().load(folder)
    assert "secret" not in str(raised.value)


def test_there_is_nothing_to_run_or_to_close(mac: Mac) -> None:
    part = mac.part()
    items = part.read()
    assert part.commands() == {} and part.to_close(items) == () and part.to_do([]) == {}
    assert [part.why_unsure(item) for item in items] == [None] * len(items)


def test_every_step_is_about_the_app_and_opens_its_pane(mac: Mac) -> None:
    privacy = "com.apple.settings.PrivacySecurity.extension?Privacy_"
    extensions = "com.apple.ExtensionsPreferences?extensionPointIdentifier=com.apple.system_extension."
    assert {table: its.place for table, its in PANES.items()} == {
        "accessibility": pane(f"{privacy}Accessibility"),
        "camera_extension": pane(f"{extensions}cmio"),
        "driver_extension": pane(f"{extensions}driver_extension"),
        "endpoint_security": pane(f"{extensions}endpoint_security"),
        "full_disk_access": pane(f"{privacy}AllFiles"),
        "input_monitoring": pane(f"{privacy}ListenEvent"),
        "network_extension": pane(f"{extensions}network_extension"),
        "screen_recording": pane(f"{privacy}ScreenCapture"),
    }
    steps = {item.name: item.step for item in mac.part().read()}
    its = PANES["full_disk_access"]
    assert steps[f"permission full_disk_access {VIEWER}"] == Step(its.todo, "for Viewer", its.place)
    assert all(step and step.opens for step in steps.values())


def test_the_docs_have_every_table() -> None:
    page = (Path(__file__).parents[1] / "docs/settings-repo.md").read_text(encoding="utf-8")
    assert [table for table in PANES if f"| `{table}` |" not in page] == []
