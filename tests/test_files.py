"""Replacing a file in one step."""

from pathlib import Path

import pytest

from kitroll import files


def test_a_file_gets_its_content_mode_and_folder(tmp_path: Path) -> None:
    path = tmp_path / "new" / "folder" / "file"
    files.replace(path, b"old")
    assert path.read_bytes() == b"old" and path.stat().st_mode & 0o777 == 0o600
    files.replace(path, b"new", 0o755)
    assert path.read_bytes() == b"new" and path.stat().st_mode & 0o777 == 0o755
    assert list(path.parent.iterdir()) == [path]


def test_a_write_that_fails_leaves_the_old_file_and_nothing_else(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "file"
    path.write_bytes(b"old")

    def full(_: int) -> None:
        raise OSError("no space left")

    monkeypatch.setattr("os.fsync", full)
    with pytest.raises(OSError, match="no space left"):
        files.replace(path, b"new")
    assert path.read_bytes() == b"old" and list(tmp_path.iterdir()) == [path]
