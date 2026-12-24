"""Apps: what Homebrew's list says, what it is asked to install, and what is in the Brewfile. With a stand-in for
Homebrew, so that nothing is installed."""

from collections.abc import Callable
from pathlib import Path

import pytest
from brew import Brew

from kitroll.apps import Apps
from kitroll.compare import apply, compare, still_waiting, store
from kitroll.errors import KitrollError
from kitroll.parts import Item, Result

# One of each form that Homebrew writes
LINES = {
    "brew you/tap/tool": 'brew "you/tap/tool", args: ["with-x"], restart_service: :changed, link: true',
    "cask viewer": 'cask "viewer"',
    "cask you/tap/editor": 'cask "you/tap/editor", trusted: true',
    'mas A "good" App': 'mas "A \\"good\\" App", id: 123',
    "tap you/tap": 'tap "you/tap", "https://example.com/you/tap.git"',
    "uv tool[extra]": 'uv "tool[extra]", with: ["one", "two"]',
    "vscode you.extension": 'vscode "you.extension"',
}


@pytest.fixture
def brew(tmp_path: Path) -> Brew:
    return Brew(tmp_path)


def items(*names: str) -> list[Item]:
    return [Item(name, LINES.get(name, '{} "{}"'.format(*name.split(" ", 1)))) for name in names]


def test_what_homebrew_lists_is_saved_in_its_own_format(brew: Brew, tmp_path: Path) -> None:
    brew.here = ["# a comment", "", *LINES.values()]
    part, folder = Apps(brew), tmp_path / "desktop"
    assert {item.name: item.value for item in part.read()} == LINES
    store(compare([part], folder, [], {}), folder)
    assert (folder / "Brewfile").read_text() == "".join(f"{line}\n" for line in LINES.values())
    assert part.load(folder) == part.read()
    (comparison,) = compare([part], folder, [], {})
    assert comparison.differences == ()


def test_the_brewfile_goes_when_nothing_is_left(brew: Brew, tmp_path: Path) -> None:
    part = Apps(brew)
    assert part.load(tmp_path) == []
    part.store(tmp_path, items("cask viewer"))
    part.store(tmp_path, [])
    part.store(tmp_path, [])
    assert not (tmp_path / "Brewfile").exists()


@pytest.mark.parametrize("line", ["cask viewer", 'cask "viewer" if true', 'system "x"; y', 'cask ""'])
def test_a_line_kitroll_doesnt_understand_is_an_error(line: str, brew: Brew, tmp_path: Path) -> None:
    """Or a save would take the item out of the folder. The error has the line, and the log doesn't."""
    brew.here = ['cask "editor"', line]
    with pytest.raises(KitrollError, match=r"brew bundle dump printed: kitroll doesn't understand line 2$") as error:
        Apps(brew).read()
    assert error.value.unlogged == f": {line}"
    (tmp_path / "Brewfile").write_text(f"{line}\n")
    with pytest.raises(KitrollError, match="Brewfile: kitroll doesn't understand line 1$"):
        Apps(brew).load(tmp_path)


def test_homebrew_gets_only_what_is_missing(brew: Brew, tmp_path: Path) -> None:
    folder, results = tmp_path / "desktop", list[Result]()
    brew.here = ['cask "editor"', 'cask "only-here"']
    part = Apps(brew)
    part.store(folder, items("cask editor", "cask viewer", "tap you/tap"))
    apply(compare([part], folder, [], None), tmp_path / "waiting.json", results.append)
    assert results == [Result("cask viewer"), Result("tap you/tap")]
    assert brew.asked == [LINES["cask viewer"], LINES["tap you/tap"]]
    (left,) = compare([part], folder, [], {})
    assert [difference.name for difference in left.differences] == ["cask only-here"] and still_waiting([left]) == {}


def test_one_that_fails_doesnt_stop_the_others_and_says_why(brew: Brew) -> None:
    brew.prints = (
        "==> Downloading https://example.com/broken-app.zip\n"
        "Error: Download failed on Cask 'broken-app' with message: 404\n"
        "Error: Cask 'not-broken-app' has another problem\n"
        "Installing broken-app has failed!\n"
        "Installing Broken Store App has failed!\n"
    )
    wanted = items("cask you/tap/broken-app", "cask viewer", 'mas broken "good" App')
    first, second, third = Apps(brew).apply(wanted)
    assert str(first.problem) == "Homebrew didn't install it" and second == Result("cask viewer")
    assert first.problem and first.problem.unlogged == (
        ":\nError: Download failed on Cask 'broken-app' with message: 404"
    )
    # Nothing names this one, so it gets the errors there are
    assert str(third.problem) == "Homebrew didn't install it (is somebody signed in to the App Store?)"
    assert third.problem and third.problem.unlogged.count("Error: ") == 2


def test_one_that_fails_without_a_word(brew: Brew) -> None:
    (result,) = Apps(brew).apply(items("cask broken"))
    assert result.problem and result.problem.unlogged == ""


def test_an_app_that_came_out_another_way_isnt_done(brew: Brew, monkeypatch: pytest.MonkeyPatch) -> None:
    part = Apps(brew)
    monkeypatch.setattr(part, "read", lambda: [Item("cask viewer", 'cask "viewer", pin: true')])
    (result,) = part.apply(items("cask viewer"))
    assert str(result.problem) == "it is on this Mac, but not in the way that was saved"


@pytest.fixture
def programs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Callable[[str], None]:
    """Puts a program on a PATH that has no other."""
    folder = tmp_path / "bin"
    folder.mkdir()
    monkeypatch.setenv("PATH", str(folder))

    def add(name: str) -> None:
        (folder / name).touch(0o755)

    return add


@pytest.mark.parametrize(
    ("name", "program", "first"),
    [("mas App", "mas", "mas"), ("uv tool", "uv", "uv"), ("vscode you.extension", "codium", "code")],
)
def test_without_the_program_that_lists_it_nobody_can_tell_whether_an_item_is_here(
    name: str, program: str, first: str, brew: Brew, programs: Callable[[str], None], tmp_path: Path
) -> None:
    """Homebrew leaves such items out of its list without a word, and a save must not take them for removed."""
    part, folder = Apps(brew), tmp_path / "desktop"
    part.store(folder, items(name, "cask viewer"))
    why = f"kitroll can't tell whether it is on this Mac, since {first} isn't on the PATH"
    (comparison,) = compare([part], folder, [], {})
    assert still_waiting([comparison]) == {name: why}
    store([comparison], folder)
    assert part.load(folder) == items(name)  # the cask is gone for sure
    programs(program)
    (comparison,) = compare([part], folder, [], {})
    assert still_waiting([comparison]) == {}


def test_a_mac_without_homebrew_leaves_the_folder_alone(brew: Brew, tmp_path: Path) -> None:
    part = Apps(brew)
    part.store(tmp_path, items("cask viewer"))
    brew.installed = False
    (comparison,) = compare([part], tmp_path, [], {})
    assert str(comparison.problem) == "brew isn't installed, or isn't on the PATH"
    store([comparison], tmp_path)
    assert part.load(tmp_path) == items("cask viewer")
