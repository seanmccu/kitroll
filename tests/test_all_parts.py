"""The list of parts."""

from pathlib import Path

from brew import Brew
from bundles import install
from defaults import Defaults
from macs import Programs

from kitroll import approved
from kitroll.all_parts import Mac, parts_of
from kitroll.machine_file import App, MachineFile


def test_each_part_gets_what_it_works_with(tmp_path: Path, applications: Path) -> None:
    (tmp_path / ".zprofile").write_text("x")
    brew = Brew(tmp_path)
    brew.here = ['cask "viewer"']
    brew.knows(viewer=("Viewer", "com.example.viewer"))
    install(applications, "Viewer", "com.example.viewer")
    Defaults(tmp_path).set("com.apple.dock", {"autohide": True})
    Defaults(tmp_path).set("com.example.viewer", {"theme": "dark"})
    install(applications, "Editor", "com.example.editor")
    editor = App(save='echo x > "$KITROLL_FILE"', apply="true")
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
        "system power_ac_sleep",
    ]
    assert len({part.noun for part in parts}) == len(parts)
