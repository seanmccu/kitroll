"""Apps: what Homebrew's list says, what it is asked to install, what was installed without it, and what is in the
files. With a stand-in for Homebrew, so that nothing is installed."""

from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import pytest
from brew import Brew
from bundles import install
from shelf import keep_nothing

from kitroll.apps import SIGNED_IN, Apps
from kitroll.casks import read_casks
from kitroll.compare import compare, restore, still_waiting, store
from kitroll.errors import KitrollError
from kitroll.machine_file import App, MachineFile
from kitroll.parts import Item, Place, Result, Step
from kitroll.runner import Completed

# One of each form that Homebrew writes
LINES = {
    "brew you/tap/tool": 'brew "you/tap/tool", args: ["with-x"], restart_service: :changed, link: true',
    "cask viewer": 'cask "viewer"',
    "cask you/tap/editor": 'cask "you/tap/editor", trusted: true',
    'mas A "good" App': 'mas "A \\"good\\" App", id: 123',
    "mas App": 'mas "App", id: 456',
    "tap you/tap": 'tap "you/tap", "https://example.com/you/tap.git"',
    "uv tool[extra]": 'uv "tool[extra]", with: ["one", "two"]',
    "vscode you.extension": 'vscode "you.extension"',
}


@pytest.fixture
def brew(tmp_path: Path) -> Brew:
    return Brew(tmp_path)


def part_of(brew: Brew, choices: MachineFile | None = None) -> Apps:
    return Apps(brew.home, brew, choices or MachineFile(), lambda: read_casks(brew))


def items(*names: str) -> list[Item]:
    lines = [LINES.get(name, '{} "{}"'.format(*name.split(" ", 1))) for name in names]
    return [
        Item(name, line, line.partition('", ')[2], need=SIGNED_IN if name.startswith("mas ") else None)
        for name, line in zip(names, lines, strict=True)
    ]


def test_what_homebrew_lists_is_saved_in_its_own_format(brew: Brew, tmp_path: Path) -> None:
    brew.here = ["# a comment", "", *LINES.values()]
    part, folder = part_of(brew), tmp_path / "desktop"
    assert {item.name: item.value for item in part.read()} == LINES
    store(compare([part], folder, [], {}), folder)
    assert (folder / "Brewfile").read_text() == "".join(f"{line}\n" for line in LINES.values())
    assert part.load(folder) == part.read()
    (comparison,) = compare([part], folder, [], {})
    assert comparison.differences == ()


def test_the_brewfile_goes_when_nothing_is_left(brew: Brew, tmp_path: Path) -> None:
    part = part_of(brew)
    assert part.load(tmp_path) == []
    part.store(tmp_path, items("cask viewer"))
    part.store(tmp_path, [])
    part.store(tmp_path, [])
    assert not (tmp_path / "Brewfile").exists()


TOKEN = '#{ENV.fetch("HOMEBREW_GITHUB_API_TOKEN")}'


@pytest.mark.parametrize(
    "line",
    [
        'brew "tool", args: ["with-x", "HEAD"], restart_service: :changed, link: false, pin: true, trusted: true',
        'cargo "ripgrep", source: "https://example.com/you/ripgrep.git"',
        'cask "you/tap/editor", args: { appdir: "~/Applications", language: "en,de" }, pin: true, trusted: true',
        'cask "editor", args: { language: "" }',
        'go "example.com/you/tool"',
        'krew "ctx"',
        'mas "Tabs\\t, \\"quotes\\", \\#{braces}, #1 and \\\\", id: 123',
        'npm "@you/tool"',
        'tap "you/tap"',
        'tap "you/tap", trusted: true',
        'tap "you/tap", "git@example.com:you/tap.git", trusted: true',
        'tap "you/tap", "ssh://git@example.com/~you/tap#1"',
        'tap "you/tap", trusted: { formulae: ["one", "two"], casks: ["three"], commands: ["four"] }',
        f'tap "you/tap", "https://you:{TOKEN}@github.com/you/homebrew-tap", trusted: true',
        'uv "tool[extra]", with: ["one", "two @ https://example.com/two.zip"], source: "git+https://example.com/tool"',
        'vscode "you.extension"',
    ],
)
def test_every_line_that_homebrew_writes_is_taken(line: str, brew: Brew, tmp_path: Path) -> None:
    """All that dump can write on a Mac, by its source in Homebrew 7.0.22 (Library/Homebrew/bundle)."""
    brew.here = [line]
    part = part_of(brew)
    (item,) = part.read()
    assert item.value == line and item.step is None
    (tmp_path / "Brewfile").write_text(f"{line}\n")
    assert part.load(tmp_path) == [item]


NOT_HOMEBREWS = [
    "cask viewer",
    'cask ""',
    'cask "viewer" if true',
    'system "touch /tmp/x"',
    'cask "viewer"; system "touch /tmp/x"',
    'brew "gh", postinstall: "touch /tmp/x"',
    'brew "gh", args: [system("touch /tmp/x").to_s]',
    'brew "gh", args: ["#{`touch /tmp/x`}"]',
    'brew "gh#{`touch /tmp/x`}"',
    r'brew "gh\\#{`touch /tmp/x`}"',
    'brew "gh#$0"',
    'brew "gh#@x"',
    'brew "gh", link: `touch /tmp/x`',
    'cask "viewer", args: { appdir: "#{`touch /tmp/x`}" }',
    'cask "viewer", args: { require_sha: "x" }',
    'cask "viewer", greedy: true',
    'mas "Viewer"',
    'mas "Viewer", id: `touch /tmp/x`.to_i',
    'tap "you/tap", "#{`touch /tmp/x`}"',
    'tap "you/tap", "#{ENV.fetch("SECRET")}"',
    'tap "you/tap", trusted: { formulae: [`touch /tmp/x`] }',
    f'uv "tool", source: "{TOKEN}"',
    'vscode "you.extension", with: ["x"]',
    'whalebrew "you/tool"',
]


@pytest.mark.parametrize("line", NOT_HOMEBREWS)
def test_a_line_in_the_repo_that_homebrew_doesnt_write_is_left_to_a_person(
    line: str, brew: Brew, tmp_path: Path
) -> None:
    """A Brewfile is Ruby, so it could run any command. The rest goes on, and the line stays where it is."""
    (tmp_path / "Brewfile").write_text(f'# by hand\n{line}\ncask "editor"\n')
    brew.here = ['cask "viewer"']
    part, results = part_of(brew), list[Result]()
    refused, editor = part.load(tmp_path)
    assert (refused.name, refused.shown, editor.name) == ("Brewfile line 2", line, "cask editor")
    assert refused.step and "line 2 isn't one that brew bundle dump writes" in refused.step.text
    assert line not in refused.step.text  # that is logged
    found = compare([part], tmp_path, [], {})
    restore(found, tmp_path / "waiting.json", keep_nothing, results.append)
    assert results == [Result("cask editor")] and brew.asked == ['cask "editor"']
    # Also for a Mac that has no waiting list with it
    store(compare([part], tmp_path, [], {}), tmp_path)
    assert (tmp_path / "Brewfile").read_text() == f'{line}\ncask "editor"\ncask "viewer"\n'


def test_a_character_that_cant_be_seen_is_written_out(brew: Brew, tmp_path: Path) -> None:
    """Or it could hide what a line does, or what a tap's address is."""
    (tmp_path / "Brewfile").write_text('system "x" \x1b[2K\ntap "you/tap", "https://example.com/\u202egnp"\n')
    refused, tap = part_of(brew).load(tmp_path)
    assert refused.shown == 'system "x" \\x1b[2K' and tap.shown == '"https://example.com/\\u202egnp"'


def test_a_line_from_homebrew_that_kitroll_doesnt_understand_is_an_error(brew: Brew) -> None:
    """Or a save would take the item out of the folder. The error has the line, and the log doesn't."""
    brew.here = ['cask "editor"', 'cask "viewer", new: true']
    with pytest.raises(KitrollError, match=r"brew bundle dump printed: kitroll doesn't understand line 2$") as error:
        part_of(brew).read()
    assert error.value.unlogged == ': cask "viewer", new: true'


def test_homebrew_gets_only_what_is_missing(brew: Brew, tmp_path: Path) -> None:
    folder, results = tmp_path / "desktop", list[Result]()
    brew.here = ['cask "editor"', 'cask "only-here"']
    part = part_of(brew)
    part.store(folder, items("cask editor", "cask viewer", "tap you/tap"))
    restore(compare([part], folder, [], None), tmp_path / "waiting.json", keep_nothing, results.append)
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
    first, second, third = part_of(brew).restore(wanted)
    assert str(first.problem) == "Homebrew didn't install it" and second == Result("cask viewer")
    assert first.problem and first.problem.unlogged == (
        ":\nError: Download failed on Cask 'broken-app' with message: 404"
    )
    # Nothing names this one, so it gets the errors there are
    assert str(third.problem) == "Homebrew didn't install it (is somebody signed in to the App Store?)"
    assert third.problem and third.problem.unlogged.count("Error: ") == 2


def test_the_app_store_comes_last_and_by_itself(brew: Brew, monkeypatch: pytest.MonkeyPatch) -> None:
    """mas can wait there forever. What is stopped with Ctrl+C then has the others already."""

    def run(args: Sequence[str], *, input: bytes = b"", **options: Any) -> Completed:
        if b"mas " in input:
            raise KeyboardInterrupt
        return Brew.run(brew, args, input=input, **options)

    monkeypatch.setattr(brew, "run", run)
    results = part_of(brew).restore(items("cask viewer", "mas App", "uv tool"))
    assert [next(results), next(results)] == [Result("cask viewer"), Result("uv tool")]
    with pytest.raises(KeyboardInterrupt):
        next(results)


def test_one_that_fails_without_a_word(brew: Brew) -> None:
    (result,) = part_of(brew).restore(items("cask broken"))
    assert result.problem and result.problem.unlogged == ""


def test_an_app_that_came_out_another_way_isnt_done(brew: Brew, monkeypatch: pytest.MonkeyPatch) -> None:
    part = part_of(brew)
    monkeypatch.setattr(part, "read", lambda: [Item("cask viewer", 'cask "viewer", pin: true')])
    (result,) = part.restore(items("cask viewer"))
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
    part, folder = part_of(brew), tmp_path / "desktop"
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
    part = part_of(brew)
    part.store(tmp_path, items("cask viewer"))
    brew.installed = False
    (comparison,) = compare([part], tmp_path, [], {})
    assert str(comparison.problem) == "brew isn't installed, or isn't on the PATH"
    store([comparison], tmp_path)
    assert part.load(tmp_path) == items("cask viewer")


# What Homebrew didn't install


def names(part: Apps) -> list[str]:
    return [item.name for item in part.read()]


def test_an_app_installed_by_hand_is_saved_as_its_cask(brew: Brew, applications: Path, tmp_path: Path) -> None:
    brew.here = ['cask "viewer"']
    brew.knows(viewer=("Viewer", "com.example.viewer"), editor=("Editor", "com.example.editor"))
    install(applications, "Viewer", "com.example.viewer")
    install(applications, "Editor", "com.example.editor")
    part, folder = part_of(brew), tmp_path / "desktop"
    assert part.read() == items("cask viewer", "cask editor") and part.gaps() == {}
    part.store(folder, part.read())
    # It is here, so a restore on this Mac doesn't ask Homebrew for it
    (comparison,) = compare([part], folder, [], None)
    assert comparison.differences == () and brew.asked == []


def test_an_app_from_somebodys_tap_isnt_taken_for_one_installed_by_hand(brew: Brew, applications: Path) -> None:
    """Homebrew's file of all casks doesn't have it."""
    brew.here = ['cask "you/tap/raiser", trusted: true', 'cask "viewer"']
    brew.knows(viewer=("Viewer", "com.example.viewer"))
    brew.taps = {"you/tap/raiser": [{"app": ["Raiser.app"], "target": "/Applications/Raiser.app"}]}
    install(applications, "Raiser", "com.example.raiser")
    assert names(part_of(brew)) == ["cask you/tap/raiser", "cask viewer"]


def test_an_app_without_a_cask_is_a_download_left_to_a_person(brew: Brew, applications: Path, tmp_path: Path) -> None:
    brew.knows(viewer=("Viewer", "com.example.viewer"))
    app, folder = install(applications, "Player 2", "com.example.player"), tmp_path / "desktop"
    folder.mkdir()
    (folder / "checklist.toml").write_text("[system]\nremote_login = true\n")
    part = part_of(brew)
    (item,) = part.read()
    part.store(folder, [item])
    assert (folder / "checklist.toml").read_text() == (
        '[download]\n"com.example.player" = "Player 2"\n\n[system]\nremote_login = true\n'
    )
    assert not (folder / "Brewfile").exists() and part.load(folder) == [item]
    # Another version can have another name
    app.rename(applications / "Player 3.app")
    (comparison,) = compare([part], folder, [], {})
    assert comparison.differences == ()

    (applications / "Player 3.app").rename(tmp_path / "gone")
    results = list[Result]()
    restore(compare([part], folder, [], None), tmp_path / "waiting.json", keep_nothing, results.append)
    assert results == [] and brew.asked == []
    (comparison,) = compare([part], folder, [], {})
    store([comparison], folder)
    assert (folder / "checklist.toml").read_text() == "[system]\nremote_login = true\n"


def test_a_download_says_where_from_and_status_asks_for_a_missing_page(brew: Brew, applications: Path) -> None:
    brew.knows(viewer=("Viewer", "com.example.viewer"))
    install(applications, "Player", "com.example.player")
    part = part_of(brew)
    (item,) = part.read()
    assert (item.name, item.shown) == ("app com.example.player", "Player")
    assert item.step == Step("download Player", "from a page that kitroll.toml doesn't name")
    assert part.gaps() == {
        "app com.example.player": "Homebrew doesn't have Player, so only its name is saved. Add the page to get it "
        'from, as download under [app."com.example.player"] in kitroll.toml'
    }
    page = "https://example.com/player"
    part = part_of(brew, MachineFile(apps={"com.example.player": App(download=page)}))
    (item,) = part.read()
    assert item.step == Step("download Player", f"from {page}", Place("this page", page)) and part.gaps() == {}
    assert item.step.text == f"download Player from {page}" and item.to_set == ""


@pytest.mark.parametrize(
    ("address", "opens"),
    [
        ("https://example.com/download?os=mac#latest", True),
        ("HTTP://127.0.0.1:8000", True),
        ("https://example.com/ü", True),
        ("example.com/download", False),
        ("/Applications/Viewer.app", False),
        ("file:///Applications/Viewer.app", False),
        ("x-apple.systempreferences:com.apple.Network-Settings.extension", False),
        ("viewer://https://example.com", False),
        ("-a Viewer https://example.com", False),
        ("https:", False),
        ("https:/Applications/Viewer.app", False),
        ("https:///Applications/Viewer.app", False),
        ("https://example.com /Applications/Viewer.app", False),
        ("https://example.com\n", False),
        ("https://example.com/\x1b[8m", False),
        ("https://example.com/\u202egpj.exe", False),  # what is after it is shown from right to left
    ],
)
def test_only_a_web_page_is_opened_and_any_address_is_shown(
    address: str, opens: bool, brew: Brew, tmp_path: Path
) -> None:
    """kitroll.toml can come from another Mac or from GitHub, and open would start an app."""
    (tmp_path / "checklist.toml").write_text('[download]\n"com.example.player" = "Player"\n')
    part = part_of(brew, MachineFile(apps={"com.example.player": App(download=address)}))
    (item,) = part.load(tmp_path)
    assert item.step and item.step.text == f"download Player from {address}".rstrip()
    assert item.step.opens == (Place("this page", address) if opens else None)


def test_only_an_app_from_the_app_store_needs_somebody_to_sign_in_there(brew: Brew) -> None:
    waits = [(item, "Homebrew didn't install it") for item in items("cask viewer", 'mas A "good" App', "uv tool")]
    place = Place("the App Store", "macappstore://showUpdatesPage")
    step = Step("sign in to the App Store", 'to get A "good" App', place, then_restore=True)
    assert part_of(brew).to_do(waits) == {'mas A "good" App': step}


def test_an_app_that_cant_be_named_isnt_saved(brew: Brew, applications: Path) -> None:
    brew.knows(viewer=("Viewer", "com.example.viewer"))
    install(applications, "Odd", "")
    part = part_of(brew)
    assert part.read() == []
    assert part.gaps() == {"app Odd": "Homebrew doesn't have it, and its Info.plist has no identifier"}


def test_an_app_store_app_is_left_to_mas(
    brew: Brew, applications: Path, programs: Callable[[str], None], tmp_path: Path
) -> None:
    """Without mas, Homebrew doesn't list it, and it has a cask only by chance. Its file of casks isn't read."""
    install(applications, "Notes", "com.example.notes", from_app_store=True)
    part = part_of(brew)
    assert part.read() == []
    assert part.gaps() == {"mas Notes": "it is from the App Store. To keep it, run brew install mas"}
    programs("mas")
    assert part.read() == [] and part.gaps() == {}


def test_without_homebrews_casks_the_apps_are_left_alone(brew: Brew, applications: Path, tmp_path: Path) -> None:
    """Or an app that has a cask would be saved as a download."""
    install(applications, "Viewer", "com.example.viewer")
    part = part_of(brew)
    part.store(tmp_path, items("cask editor"))
    (comparison,) = compare([part], tmp_path, [], {})
    assert "Homebrew has no list of its casks" in str(comparison.problem) and part.gaps() == {}
    store([comparison], tmp_path)
    assert part.load(tmp_path) == items("cask editor")


@pytest.mark.parametrize("text", ['download = "x"', '[download]\n"com.example.player" = 1'])
def test_a_checklist_that_was_changed_by_hand_is_an_error(text: str, brew: Brew, tmp_path: Path) -> None:
    (tmp_path / "checklist.toml").write_text(text)
    with pytest.raises(KitrollError, match="checklist.toml: download must be a table with a name for each app"):
        part_of(brew).load(tmp_path)


def test_tools_that_nothing_else_accounts_for_are_named(brew: Brew, tmp_path: Path) -> None:
    def tool(path: str, mode: int = 0o755) -> Path:
        file = brew.home / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.touch(mode)
        return file

    outside = tmp_path / "elsewhere"
    brew.home = tmp_path / "home"
    links = {
        "claude": tool(".local/share/claude/versions/2"),
        "ruff": tool(".local/share/uv/tools/ruff/bin/ruff"),
        "code": outside,
        "dangling": brew.home / "gone",
    }
    outside.touch(0o755)
    for name in ("own", "listed"):
        tool(f".local/bin/{name}")
    tool(".local/bin/env", 0o644)
    for name, target in links.items():
        (brew.home / ".local/bin" / name).symlink_to(target)
    part = part_of(brew, MachineFile(files=(".local/bin/listed",)))
    assert part.read() == []
    assert part.gaps().keys() == {"tool claude", "tool own"}
    assert part.gaps()["tool own"] == (
        "Homebrew didn't install it. To keep it, get it from there, or if it is a script of yours, add .local/bin/own "
        "to files in kitroll.toml"
    )
