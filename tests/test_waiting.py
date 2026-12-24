"""The waiting list on the disk."""

from pathlib import Path

import pytest

from kitroll import waiting
from kitroll.errors import KitrollError


def test_the_list_comes_back_as_it_was_written(tmp_path: Path) -> None:
    path = tmp_path / ".kitroll" / "waiting.json"
    names = {"mas CotEditor": "nobody was signed in to the App Store", "file .zprofile": ""}
    waiting.write(path, names)
    assert waiting.read(path) == names
    waiting.write(path, {})
    assert waiting.read(path) == {}


def test_no_list_is_not_an_empty_one(tmp_path: Path) -> None:
    path = tmp_path / "waiting.json"
    waiting.write(path, None)  # there is none to remove
    assert waiting.read(path) is None
    waiting.write(path, {})
    waiting.write(path, None)
    assert waiting.read(path) is None


@pytest.mark.parametrize("text", ["", "[]", '{"file .zprofile": 1}', "\xff"])
def test_a_list_kitroll_didnt_write_is_an_error(text: str, tmp_path: Path) -> None:
    path = tmp_path / "waiting.json"
    path.write_text(text, encoding="latin-1")
    with pytest.raises(KitrollError, match="waiting.json isn't as kitroll wrote it. Delete it"):
        waiting.read(path)
