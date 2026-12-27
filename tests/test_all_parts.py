"""The list of parts."""

from pathlib import Path

import pytest
from brew import Brew
from bundles import install
from defaults import Defaults
from macs import Programs
from privacy import Privacy

from kitroll import approved, permissions
from kitroll.all_parts import Mac, parts_of
from kitroll.machine_file import App, MachineFile


def test_each_part_gets_what_it_works_with(tmp_path: Path, applications: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / ".zprofile").write_text("x")
    brew = Brew(tmp_path)
    brew.here = ['cask "viewer"']
    brew.knows(viewer=("Viewer", "com.example.viewer"))
    install(applications, "Viewer", "com.example.viewer")
    Defaults(tmp_path).set("com.apple.dock", {"autohide": True})
    Defaults(tmp_path).set("com.example.viewer", {"theme": "dark"})
    install(applications, "Editor", "com.example.editor")
    privacy = Privacy(tmp_path)
    privacy.allow("kTCCServiceAccessibility", "com.example.viewer")
    monkeypatch.setattr(permissions, "RECORD", privacy.record)
    editor = App(save='echo x > "$KITROLL_FILE"', restore="true")
    choices = MachineFile(files=(".zprofile",), apps={"com.example.editor": editor})
    parts = parts_of(Mac(tmp_path, Programs(), choices, tmp_path / "approved.json"))
    for part in parts:
        approved.add(tmp_path / "approved.json", part.commands())
    assert [part.read()[0].name for part in parts] == [
        "file .zprofile",
        "cask viewer",
        "setting com.apple.dock autohide",
        "setting com.example.viewer theme",
        "export com.example.editor",
        "permission accessibility com.example.viewer",
        "system power_ac_sleep",
    ]
    assert len({part.noun for part in parts}) == len(parts)


def test_homebrews_casks_are_read_only_once(tmp_path: Path, applications: Path) -> None:
    """The file is large, and two parts need it: one for the cask of an app, and one for where it has its settings."""
    brew = Brew(tmp_path)
    brew.knows(viewer=("Viewer", "com.example.viewer", "~/.viewer"))
    install(applications, "Viewer", "com.example.viewer")
    (tmp_path / ".viewer").mkdir()
    parts = parts_of(Mac(tmp_path, Programs(), MachineFile(), tmp_path / "approved.json"))
    [cask] = parts[1].read()
    assert cask.name == "cask viewer"
    (file,) = tmp_path.rglob("*.payload")
    file.write_text("damaged")
    parts[3].read()
    assert "~/.viewer" in parts[3].gaps()["setting com.example.viewer"]
