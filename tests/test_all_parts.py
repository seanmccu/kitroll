"""The list of parts."""

from pathlib import Path

from brew import Brew

from kitroll.all_parts import Mac, parts_of
from kitroll.machine_file import MachineFile


def test_each_part_gets_what_it_works_with(tmp_path: Path) -> None:
    (tmp_path / ".zprofile").write_text("x")
    brew = Brew(tmp_path)
    brew.here = ['cask "viewer"']
    parts = parts_of(Mac(tmp_path, brew, MachineFile(files=(".zprofile",))))
    assert [item.name for part in parts for item in part.read()] == ["file .zprofile", "cask viewer"]
    assert len({part.noun for part in parts}) == len(parts)
