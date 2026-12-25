"""What somebody allowed the apps on a Mac: what counts as allowed, what is in the checklist, and what a person gets to
do. With a made-up record and made-up output, so that nothing of this Mac's is read."""

import sqlite3
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from bundles import install
from privacy import COLUMNS, LIMITED, REFUSED, UNKNOWN, Privacy, extension, listing

from kitroll import permissions, waiting
from kitroll.compare import apply, compare, gaps, protected, still_waiting, store
from kitroll.errors import KitrollError
from kitroll.parts import Result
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
"com.example.tunnel.network" = "Tunnel Extension"
"""
TUNNELS = f"extension network_extension {TUNNEL}"


@pytest.fixture
def mac(tmp_path: Path, applications: Path, monkeypatch: pytest.MonkeyPatch) -> Privacy:
    """Two apps with permissions, and one with an extension."""
    install(applications, "Viewer", VIEWER)
    install(applications, "Editor", EDITOR)
    (install(applications, "Tunnel", "com.example.tunnel") / permissions.INSIDE / f"{TUNNEL}.systemextension").mkdir(
        parents=True
    )
    mac = Privacy(tmp_path)
    monkeypatch.setattr(permissions, "RECORD", mac.record)
    mac.allow(ACCESSIBILITY, VIEWER)
    mac.allow(ACCESSIBILITY, EDITOR)
    mac.allow(FILES, VIEWER)
    mac.printed = listing(network_extension=[extension(TUNNEL, "Tunnel Extension")])
    return mac


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    (tmp_path / "desktop").mkdir()
    return tmp_path / "desktop"


def names(mac: Privacy) -> list[str]:
    return sorted(item.name for item in Permissions(mac).read())


def save(mac: Privacy, folder: Path) -> str:
    """What a save leaves in the checklist."""
    store(compare([Permissions(mac)], folder, [], {}), folder)
    checklist = folder / "checklist.toml"
    return checklist.read_text() if checklist.exists() else ""


def test_a_save_puts_them_in_the_checklist_and_a_second_one_finds_nothing(mac: Privacy, folder: Path) -> None:
    others = '[download]\n"com.example.player" = "Player"  # a comment\n'
    (folder / "checklist.toml").write_text(f"{others}\n[system]\nremote_login = true\n")
    one, two, three = SAVED.split("\n\n")
    assert save(mac, folder) == "\n\n".join(
        [one, others.strip(), two, three.strip(), "[system]\nremote_login = true\n"]
    )
    (comparison,) = compare([Permissions(mac)], folder, [], {})
    assert comparison.differences == ()
    Permissions(mac).store(folder, [])
    assert (folder / "checklist.toml").read_text() == f"{others}\n[system]\nremote_login = true\n"


def test_the_checklist_goes_when_nothing_is_left(mac: Privacy, folder: Path) -> None:
    assert Permissions(mac).load(folder) == []
    assert save(mac, folder) == SAVED
    mac.change("UPDATE access SET auth_value = 0")
    mac.printed = listing()
    save(mac, folder)
    assert not (folder / "checklist.toml").exists()


def test_what_was_refused_is_never_saved(mac: Privacy, folder: Path) -> None:
    mac.allow(SCREEN, EDITOR, REFUSED)
    mac.allow(ACCESSIBILITY, EDITOR, REFUSED)
    assert names(mac) == [
        TUNNELS,
        f"permission accessibility {VIEWER}",
        f"permission full_disk_access {VIEWER}",
    ]
    assert Permissions(mac).gaps() == {}


def test_one_that_is_taken_back_leaves_the_folder(mac: Privacy, folder: Path) -> None:
    save(mac, folder)
    mac.allow(ACCESSIBILITY, EDITOR, REFUSED)
    mac.change("DELETE FROM access WHERE service = ?", FILES)
    assert "Editor" not in (text := save(mac, folder)) and "full_disk_access" not in text


@pytest.mark.parametrize("value", [UNKNOWN, LIMITED, 5])
def test_one_that_is_neither_allowed_nor_refused_isnt_saved_and_stays_if_it_was(
    value: int, mac: Privacy, folder: Path
) -> None:
    mac.allow(ACCESSIBILITY, EDITOR, value)
    assert f"permission accessibility {EDITOR}" not in names(mac)
    assert Permissions(mac).gaps() == {}
    mac.allow(ACCESSIBILITY, EDITOR)
    save(mac, folder)
    mac.allow(ACCESSIBILITY, EDITOR, value)
    assert save(mac, folder) == SAVED


def test_an_app_that_is_gone_is_never_saved_or_listed(
    mac: Privacy, folder: Path, applications: Path, logged: Callable[[], str]
) -> None:
    save(mac, folder)
    (applications / "Editor.app").rename(applications / "Editor.old")
    (applications / "Tunnel.app").rename(applications / "Tunnel.old")
    part = Permissions(mac)
    assert sorted(item.name for item in part.read()) == [
        f"permission accessibility {VIEWER}",
        f"permission full_disk_access {VIEWER}",
    ]
    assert part.gaps() == {}
    assert f"permission accessibility {EDITOR} isn't saved: the app isn't here" in logged()
    assert f"{TUNNELS} isn't saved: no app here has it" in logged()
    assert "Editor" not in (text := save(mac, folder)) and "Tunnel" not in text


def test_only_four_permissions_are_read(mac: Privacy) -> None:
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
    mac: Privacy, tmp_path: Path, applications: Path, logged: Callable[[], str]
) -> None:
    """Such as the helper of SSH, which has Full Disk Access if that is on for Remote Login."""
    before = names(mac)
    install(applications, "Maps", "com.apple.example")
    mac.allow(SCREEN, "com.apple.example")
    mac.allow(FILES, "/usr/libexec/example", client_type=1)
    mac.allow(FILES, f"{tmp_path}/bin/tool", client_type=1)
    mac.allow(INPUT, "/usr/libexec/refused", REFUSED, client_type=1)
    part = Permissions(mac)
    assert sorted(item.name for item in part.read()) == before
    assert part.gaps() == {}
    lines = logged()
    assert "permission screen_recording com.apple.example isn't saved: the app is Apple's" in lines
    program = "isn't saved: it is for a program and not an app"
    assert f"permission full_disk_access /usr/libexec/example {program}" in lines
    assert f"permission full_disk_access ~/bin/tool {program}" in lines
    assert "refused" not in lines


def test_without_full_disk_access_permissions_wait_and_extensions_still_count(mac: Privacy, folder: Path) -> None:
    save(mac, folder)
    mac.printed = listing()
    mac.record.chmod(0)
    part = Permissions(mac)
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
        '\n[network_extension]\n"com.example.tunnel.network" = "Tunnel Extension"\n', ""
    )
    mac.record.chmod(0o600)
    assert part.read() and part.protected([]) == [] and part.gaps() == {}


def test_skip_takes_all_permissions_at_once(mac: Privacy, folder: Path) -> None:
    """Also the message about Full Disk Access, for somebody who doesn't want to give it."""
    save(mac, folder)
    mac.record.chmod(0)
    comparisons = compare([Permissions(mac)], folder, ["permission"], {})
    assert protected(comparisons, ()) == [] and gaps(comparisons, ["permission"]) == {}
    store(comparisons, folder)
    assert (folder / "checklist.toml").read_text() == f'[network_extension]\n"{TUNNEL}" = "Tunnel Extension"\n'


def test_the_record_is_opened_only_if_it_can_be_read_and_never_to_change_it(
    mac: Privacy, monkeypatch: pytest.MonkeyPatch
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
    mac.record.chmod(0)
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
    statement: str, error: str, mac: Privacy, folder: Path
) -> None:
    save(mac, folder)
    mac.change(statement)
    (comparison,) = compare([Permissions(mac)], folder, [], {})
    assert str(comparison.problem) == error
    store([comparison], folder)
    assert (folder / "checklist.toml").read_text() == SAVED


def test_a_record_that_is_no_database_is_an_error_too(mac: Privacy) -> None:
    mac.record.write_bytes(b"secret" * 1000)
    with pytest.raises(KitrollError, match="^kitroll can't read macOS's record of permissions$"):
        Permissions(mac).read()


def test_an_extension_counts_once_and_only_while_it_is_on(mac: Privacy) -> None:
    old = extension(TUNNEL, "Tunnel Extension", "terminated waiting to uninstall on reboot", "1.1/2")
    mac.printed = listing(network_extension=[old, extension(TUNNEL, "Tunnel Extension")])
    assert [name for name in names(mac) if name.startswith("extension")] == [TUNNELS]
    mac.printed = listing(network_extension=[old])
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
    state: str, stays: bool, mac: Privacy, folder: Path
) -> None:
    save(mac, folder)
    mac.printed = listing(network_extension=[extension(TUNNEL, "Tunnel Extension", state)])
    assert TUNNELS not in names(mac)
    assert ("Tunnel" in save(mac, folder)) is stays


def test_an_extension_that_waits_for_the_user_is_never_on(mac: Privacy) -> None:
    line = extension(TUNNEL, "Tunnel Extension", "activated waiting for user")
    mac.printed = listing(network_extension=[f"*{line}"])
    assert TUNNELS not in names(mac)


def test_an_extension_without_a_name_has_its_identifier(mac: Privacy) -> None:
    mac.printed = listing(network_extension=[extension(TUNNEL, "")])
    assert [item.shown for item in Permissions(mac).read() if item.name.startswith("extension")] == [TUNNEL]


def test_each_kind_of_extension_has_its_own_table(mac: Privacy, applications: Path) -> None:
    kinds = {
        "cmio": "camera_extension",
        "driver_extension": "driver_extension",
        "endpoint_security": "endpoint_security",
        "network_extension": "network_extension",
    }
    for kind in kinds:
        inside = applications / "Tunnel.app" / permissions.INSIDE
        (inside / f"com.example.{kind}.systemextension").mkdir()
    mac.printed = listing(**{kind: [extension(f"com.example.{kind}", kind)] for kind in kinds})
    assert [name for name in names(mac) if name.startswith("extension")] == [
        f"extension {table} com.example.{kind}" for kind, table in kinds.items()
    ]


GOOD = listing(network_extension=[extension(TUNNEL, "Tunnel Extension")])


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
def test_output_that_looks_different_is_an_error_and_not_nothing(printed: str, mac: Privacy, folder: Path) -> None:
    """Or a save would take it out of the folder. The error shows the output, and the log doesn't."""
    save(mac, folder)
    mac.printed = printed
    (comparison,) = compare([Permissions(mac)], folder, [], {})
    problem = comparison.problem
    assert str(problem) == "kitroll doesn't understand what systemextensionsctl printed"
    assert problem and problem.unlogged == f":\n{printed.strip()}"
    store([comparison], folder)
    assert (folder / "checklist.toml").read_text() == SAVED


def test_on_a_mac_that_differs_it_waits_for_a_person(mac: Privacy, folder: Path, tmp_path: Path) -> None:
    part, left, results = Permissions(mac), tmp_path / "waiting.json", list[Result]()
    save(mac, folder)
    mac.allow(ACCESSIBILITY, VIEWER, REFUSED)
    mac.printed = listing()
    apply(compare([part], folder, [], None), left, results.append)
    assert results == [] and list(part.apply([])) == []  # kitroll doesn't do these
    settings = "allow {} in System Settings >"
    assert waiting.read(left) == {
        TUNNELS: f"{settings.format('Tunnel Extension')} General > Login Items & Extensions > Network Extensions",
        f"permission accessibility {VIEWER}": (
            f"{settings.format('Viewer')} Privacy & Security > "
            "Accessibility (Device Control and Data Access in macOS 27)"
        ),
    }
    mac.allow(ACCESSIBILITY, VIEWER)
    mac.printed = GOOD
    assert still_waiting(compare([part], folder, [], waiting.read(left))) == {}


def test_a_new_name_of_an_app_is_no_difference(mac: Privacy, folder: Path, applications: Path) -> None:
    save(mac, folder)
    (applications / "Viewer.app").rename(applications / "Viewer 2.app")
    assert compare([Permissions(mac)], folder, [], {})[0].differences == ()


@pytest.mark.parametrize(
    "text", ['accessibility = "secret"', "[network_extension]\na = 1", "[full_disk_access]\na = true"]
)
def test_a_checklist_that_was_changed_by_hand_is_an_error(text: str, mac: Privacy, folder: Path) -> None:
    (folder / "checklist.toml").write_text(text)
    with pytest.raises(KitrollError, match="must be a table with a name for each identifier") as raised:
        Permissions(mac).load(folder)
    assert "secret" not in str(raised.value)


def test_there_is_nothing_to_run_or_to_close(mac: Privacy) -> None:
    part = Permissions(mac)
    items = part.read()
    assert part.commands() == {} and part.to_close(items) == ()
    assert [part.why_unsure(item) for item in items] == [None] * len(items)
