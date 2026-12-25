"""What two parts share in a Mac's folder, settings.toml and data/: whose is what, and that each leaves the other's
alone. With a stand-in for plutil and defaults."""

from datetime import datetime
from pathlib import Path

import pytest
from accounts import Account, save

from kitroll.errors import KitrollError
from kitroll.macos_settings import MacosSettings, known
from kitroll.saved_settings import is_apples, load_apps, store_apps

DOCK, GLOBAL = "com.apple.dock", "NSGlobalDomain"
VIEWER, PAINTER = "com.example.viewer", "com.example.painter"
APPS: dict[str, dict[str, object]] = {
    PAINTER: {"brushes": {"Fine": {"width": 0.5}}, "theme": "dark"},
    VIEWER: {"zoom": 1.5, "tabs": True, "recent folders": ["~/Pictures"]},
}


@pytest.fixture
def mac(tmp_path: Path) -> Account:
    """A Mac with a macOS setting for each of the two places."""
    mac = Account(tmp_path)
    mac.set(DOCK, {"autohide": True})
    mac.set(GLOBAL, {"NSUserKeyEquivalents": {"Zoom": "@z"}})
    return mac


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    path = tmp_path / "desktop"
    path.mkdir()
    return path


def in_folder(folder: Path) -> dict[str, bytes]:
    """The text of every file, by its path."""
    return {str(path.relative_to(folder)): path.read_bytes() for path in folder.rglob("*") if path.is_file()}


@pytest.mark.parametrize(
    ("domain", "apples"),
    [
        (GLOBAL, True),
        (DOCK, True),
        ("com.apple.made-up", True),  # also one that isn't on the list
        (f"currentHost {GLOBAL}", True),
        ("currentHost com.apple.screensaver", True),
        (VIEWER, False),
        (f"currentHost {VIEWER}", False),
        ("com.applesauce.viewer", False),
        ("org.example.com.apple.viewer", False),
        ("NSGlobalDomainViewer", False),
        ("com", False),
    ],
)
def test_the_name_says_whose_settings_they_are(domain: str, apples: bool) -> None:
    assert is_apples(domain) is apples


def test_all_domains_on_the_list_are_apples() -> None:
    """Or a save would leave them where they are, and add them once more."""
    assert [domain for domain in known() if not is_apples(domain)] == []


def test_both_are_in_one_folder_and_each_loads_only_its_own(mac: Account, folder: Path) -> None:
    save(mac, folder)
    store_apps(mac, folder, APPS)
    assert (folder / "settings.toml").read_text() == (
        '["com.apple.dock"]\n'
        "autohide = true  # hide the Dock automatically\n"
        "\n"
        '["com.example.painter"]\n'
        'theme = "dark"\n'
        "\n"
        '["com.example.viewer"]\n'
        '"recent folders" = ["~/Pictures"]\n'
        "tabs = true\n"
        "zoom = 1.5\n"
    )
    assert in_folder(folder).keys() == {
        "settings.toml",
        "data/NSGlobalDomain/NSUserKeyEquivalents.plist",
        "data/com.example.painter.plist",
    }
    assert load_apps(mac, folder) == APPS
    assert [(item.name, item.step) for item in MacosSettings(mac).load(folder)] == [
        ("setting com.apple.dock autohide", None),
        ("setting NSGlobalDomain NSUserKeyEquivalents Zoom", None),
    ]


def test_a_store_of_macos_settings_leaves_the_apps_as_they_are(mac: Account, folder: Path) -> None:
    store_apps(mac, folder, APPS)
    settings = folder / "settings.toml"
    settings.write_text(settings.read_text().replace("tabs = true", "tabs = true  # a comment"))
    # What an app exports itself, with any name
    for name in ("export.json", "Presets.plist"):
        (folder / "data" / VIEWER).mkdir(exist_ok=True)
        (folder / "data" / VIEWER / name).write_text("made up")
    before = in_folder(folder)
    save(mac, folder)
    after = in_folder(folder)
    assert after.keys() - before.keys() == {"data/NSGlobalDomain/NSUserKeyEquivalents.plist"}
    dock = b'["com.apple.dock"]\nautohide = true  # hide the Dock automatically\n\n'
    assert after == after | before | {"settings.toml": dock + before["settings.toml"]}
    # And when nothing of macOS's is left
    mac.set(DOCK, {})
    mac.set(GLOBAL, {})
    save(mac, folder)
    assert in_folder(folder) == before


def test_a_store_of_apps_leaves_the_macos_settings_as_they_are(mac: Account, folder: Path) -> None:
    save(mac, folder)
    # From a Mac with a newer kitroll
    (folder / "data/com.apple.made-up").mkdir()
    (folder / "data/com.apple.made-up/Some things.plist").write_text("made up")
    (folder / "data/com.apple.made-up.plist").write_text("made up")
    with (folder / "settings.toml").open("a") as f:
        f.write('\n["com.apple.made-up"]\nsize = 1  # a comment\n')
    before = in_folder(folder)
    store_apps(mac, folder, APPS)
    after = in_folder(folder)
    assert after.keys() - before.keys() == {"data/com.example.painter.plist"}
    assert after["settings.toml"].startswith(before["settings.toml"])
    assert after == after | before | {"settings.toml": after["settings.toml"]}
    # With one app less, only its own go
    store_apps(mac, folder, {VIEWER: APPS[VIEWER]})
    assert load_apps(mac, folder) == {VIEWER: APPS[VIEWER]}
    assert in_folder(folder).keys() == before.keys()
    store_apps(mac, folder, {})
    assert in_folder(folder) == before and load_apps(mac, folder) == {}


@pytest.mark.parametrize("value", [{}, {"a": [1, {"b": b"x"}]}, [["a"]], [{"a": 1}], b"x", datetime(2026, 1, 2)])
def test_what_doesnt_fit_on_a_line_is_in_the_file_of_its_app(value: object, mac: Account, folder: Path) -> None:
    names = ("plain", "with/slash", "../up", "a # and\na new line", "", "ключ")
    settings = {name: value for name in names}
    store_apps(mac, folder, {VIEWER: settings})
    assert in_folder(folder).keys() == {f"data/{VIEWER}.plist"}
    assert load_apps(mac, folder) == {VIEWER: settings}
    # With values that do fit, the file goes
    fitting = dict.fromkeys(names, "text")
    store_apps(mac, folder, {VIEWER: fitting})
    assert in_folder(folder).keys() == {"settings.toml"} and load_apps(mac, folder) == {VIEWER: fitting}


def test_a_folder_without_settings_has_no_apps(mac: Account, folder: Path) -> None:
    assert load_apps(mac, folder) == {}
    store_apps(mac, folder, {})
    assert in_folder(folder) == {}


def test_a_name_without_a_table_is_an_error_for_the_part_that_it_belongs_to(mac: Account, folder: Path) -> None:
    (folder / "settings.toml").write_text(f'"{VIEWER}" = "secret"\n')
    assert MacosSettings(mac).load(folder) == []
    with pytest.raises(KitrollError, match=r'settings.toml: "com.example.viewer" must be a table') as raised:
        load_apps(mac, folder)
    assert "secret" not in str(raised.value)
