"""Which commands from kitroll.toml may run on this Mac."""

from pathlib import Path

import pytest

from kitroll import approved

PAIR = [("save", "viewer --export made-up-path"), ("restore", "viewer --import made-up-path")]
VIEWER, EDITOR = {"export viewer": PAIR}, {"export editor": PAIR}


@pytest.fixture
def path(tmp_path: Path) -> Path:
    return tmp_path / "home/approved.json"


def test_what_was_approved_isnt_new_and_the_file_never_has_its_text(path: Path) -> None:
    assert approved.new(path, VIEWER) == VIEWER and not path.exists()
    approved.add(path, VIEWER)
    assert approved.new(path, VIEWER) == {}
    assert approved.new(path, VIEWER | EDITOR) == EDITOR  # the same commands for another app
    approved.add(path, EDITOR)
    assert approved.new(path, VIEWER | EDITOR) == {}
    text = path.read_text(encoding="utf-8")
    assert "export viewer" in text and "made-up-path" not in text and path.stat().st_mode & 0o777 == 0o600


@pytest.mark.parametrize(
    "changed",
    [[("save", "other"), PAIR[1]], [PAIR[0], ("restore", "other")], [("save", PAIR[1][1]), ("restore", PAIR[0][1])]],
)
def test_a_change_to_one_command_makes_it_new_and_so_does_changing_it_back(
    path: Path, changed: list[tuple[str, str]]
) -> None:
    approved.add(path, VIEWER)
    assert approved.new(path, {"export viewer": changed}) == {"export viewer": changed}
    approved.add(path, {"export viewer": changed})
    assert approved.new(path, VIEWER) == VIEWER


@pytest.mark.parametrize("text", ["", "{", '["export viewer"]', '{"export viewer": true}'])
def test_a_file_that_kitroll_didnt_write_approves_nothing(path: Path, text: str) -> None:
    path.parent.mkdir()
    path.write_text(text, encoding="utf-8")
    assert approved.new(path, VIEWER) == VIEWER
    approved.add(path, VIEWER)
    assert approved.new(path, VIEWER) == {}
