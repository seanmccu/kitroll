"""The list of parts."""

from pathlib import Path

from brew import Brew
from defaults import Defaults
from macs import Programs

from kitroll.all_parts import Mac, parts_of
from kitroll.machine_file import MachineFile


def test_each_part_gets_what_it_works_with(tmp_path: Path) -> None:
    (tmp_path / ".zprofile").write_text("x")
    brew = Brew(tmp_path)
    brew.here = ['cask "viewer"']
    Defaults(tmp_path).set("com.apple.dock", {"autohide": True})
    parts = parts_of(Mac(tmp_path, Programs(), MachineFile(files=(".zprofile",))))
    first = [part.read()[0].name for part in parts]
    assert first == ["file .zprofile", "cask viewer", "setting com.apple.dock autohide", "system power_ac_sleep"]
    assert len({part.noun for part in parts}) == len(parts)
