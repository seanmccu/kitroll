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


def test_a_file_with_nothing_left_in_it_goes(tmp_path: Path) -> None:
    path = tmp_path / "new" / "file"
    files.replace_or_remove(path, "")
    files.replace_or_remove(path, "téxt\n")
    assert path.read_text(encoding="utf-8") == "téxt\n" and path.stat().st_mode & 0o777 == 0o644
    files.replace_or_remove(path, "")
    assert not path.exists()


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


def test_a_throwaway_file_is_only_for_the_user_and_is_gone_afterwards() -> None:
    with files.throwaway("name") as path:
        path.write_text("x", encoding="utf-8")
        assert path.name == "name" and path.parent.stat().st_mode & 0o777 == 0o700
    assert not path.parent.exists()
