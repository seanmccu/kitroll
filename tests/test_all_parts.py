"""The list of parts."""

from pathlib import Path

from kitroll.all_parts import Mac, parts_of
from kitroll.machine_file import MachineFile
from kitroll.runner import SubprocessRunner


def test_each_part_gets_what_the_user_decided(tmp_path: Path) -> None:
    (tmp_path / ".zprofile").write_text("x")
    parts = parts_of(Mac(tmp_path, SubprocessRunner(), MachineFile(files=(".zprofile",))))
    assert [item.name for part in parts for item in part.read()] == ["file .zprofile"]
    assert len({part.noun for part in parts}) == len(parts)
