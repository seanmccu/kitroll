"""Finding the cask of an app that was installed by hand. With made-up apps and casks in throwaway folders, and a fake
Homebrew."""

import json
import os
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

import pytest
from bundles import install

from kitroll.casks import App, Cask, apps_in, find_cask, read_casks, read_tap_casks
from kitroll.errors import KitrollError
from kitroll.runner import Completed

EDITOR = [[":app", ["Editor.app"]], [":zap", {":trash": ["~/Library/Caches/com.example.editor"]}]]


class Homebrew:
    """Knows where its cache is, and about casks from taps what the test says."""

    def __init__(self, cache: Path) -> None:
        self.cache, self.info, self.asked = cache, "", list[str]()

    def run(
        self,
        args: Sequence[str],
        *,
        input: bytes = b"",
        env: Mapping[str, str] | None = None,
        cwd: Path | None = None,
        timeout: float | None = None,
        check: bool = True,
    ) -> Completed:
        if args[1:4] == ["info", "--json=v2", "--cask"]:
            self.asked = [*args[4:]]
            return Completed(0, self.info.encode(), "")
        assert args == ["brew", "--cache"], f"no test may run {args}"
        return Completed(0, f"{self.cache}\n".encode(), "")

    def write(self, data: object, tag: str = "arm64_made_up", age: int = 0) -> Path:
        """Write the file with the casks. age is in seconds."""
        path = self.cache / f"api/internal/packages.{tag}.jws.json.payload"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f'{{"signature": "x"}}\n{json.dumps(data, ensure_ascii=False)}', encoding="utf-8")
        os.utime(path, (1_800_000_000 - age,) * 2)
        return path

    def casks(self, **artifacts: object) -> list[Cask]:
        """What is read from a file with these casks, each with its raw_artifacts."""
        self.write({"casks": {token: {"raw_artifacts": artifacts[token]} for token in artifacts}})
        return read_casks(self)


@pytest.fixture
def homebrew(tmp_path: Path) -> Homebrew:
    return Homebrew(tmp_path / "cache")


def app(name: str, identifier: str | None) -> App:
    return App(Path(f"/Applications/{name}.app"), name, identifier, from_app_store=False)


def cask(token: str, *apps: str, removes: str = "") -> Cask:
    return Cask(token, frozenset(apps), removes)


def test_the_apps_in_a_folder_and_one_folder_deeper(applications: Path) -> None:
    editor = install(applications, "Editor 2.5", "com.example.editor")
    player = install(applications, "Player", "com.example.player", from_app_store=True)
    tool = install(applications / "Suite", "Tool", "com.example.tool")
    install(applications / "Suite/Deeper", "Helper", "com.example.helper")
    install(tool / "Contents", "Inside", "com.example.inside")
    install(applications, "Mail", "com.apple.made-up")
    (applications / "notes.txt").touch()
    assert apps_in(applications) == [
        App(editor, "Editor 2.5", "com.example.editor", False),
        App(player, "Player", "com.example.player", True),
        App(tool, "Tool", "com.example.tool", False),
    ]


def test_an_app_whose_info_plist_cant_be_read_is_listed_without_an_identifier(
    applications: Path, logged: Callable[[], str]
) -> None:
    broken = install(applications, "Broken", "com.example.broken") / "Contents/Info.plist"
    broken.write_bytes(b"<plist><dict><key>CFBundleIdentifier</key>")
    (install(applications, "Missing", "com.example.missing") / "Contents/Info.plist").unlink()
    (applications / "Nothing.app").symlink_to(applications / "gone")
    install(applications, "Number", 5)
    install(applications, "Empty", "")
    install(applications, "Whole", "com.example.whole")
    assert [(app.name, app.identifier) for app in apps_in(applications)] == [
        ("Broken", None),
        ("Empty", None),
        ("Missing", None),
        ("Nothing", None),
        ("Number", None),
        ("Whole", "com.example.whole"),
    ]
    assert f"no identifier in {broken}: " in logged()


def test_a_folder_that_cant_be_read_is_an_error(applications: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (applications / "Suite").mkdir()
    listing = Path.iterdir

    def refuse(path: Path) -> object:
        if path.name == "Suite":
            raise PermissionError(13, "Permission denied", str(path))
        return listing(path)

    monkeypatch.setattr(Path, "iterdir", refuse)
    with pytest.raises(PermissionError):
        apps_in(applications)


def test_the_casks_are_read_from_homebrews_file(homebrew: Homebrew) -> None:
    zap = [":zap", {":trash": ["~/Library/com.example.renamed", "~/Bücher"]}]
    casks = homebrew.casks(
        editor=EDITOR,
        renamed=[
            [":app", ["folder/Old.app"], {":target": "/Applications/New.app"}],
            [":uninstall", {":quit": "x"}],
            zap,
        ],
        package=[[":pkg", ["Package.pkg"]], [":uninstall", {":pkgutil": "com.example.package"}], [":zap"]],
        font=[[":font", ["Font.ttf"]]],
    )
    assert [(cask.token, set(cask.apps)) for cask in casks] == [
        ("editor", {"Editor"}),
        ("renamed", {"New"}),
        ("package", set()),
        ("font", set()),
    ]
    assert casks[1].removes == '{":quit": "x"}\n{":trash": ["~/Library/com.example.renamed", "~/Bücher"]}'
    assert casks[2].removes == '{":pkgutil": "com.example.package"}' and casks[3].removes == ""


def test_an_app_from_a_folder_is_found_among_the_casks_in_the_file(homebrew: Homebrew, applications: Path) -> None:
    install(applications, "Editor", "com.example.editor")
    install(applications, "New", "com.example.other")
    install(applications, "Unknown", "com.example.unknown")
    casks = homebrew.casks(editor=EDITOR, renamed=[[":app", ["Old.app"], {":target": "New.app"}]])
    assert [find_cask(app, casks) for app in apps_in(applications)] == ["editor", "renamed", None]


def test_the_newest_file_counts(homebrew: Homebrew) -> None:
    homebrew.write({"casks": {"old": {"raw_artifacts": EDITOR}}}, "arm64_b", age=60)
    homebrew.write({"casks": {"new": {"raw_artifacts": EDITOR}}}, "arm64_a")
    homebrew.write({"casks": {"older": {"raw_artifacts": EDITOR}}}, "arm64_c", age=120)
    assert [cask.token for cask in read_casks(homebrew)] == ["new"]


def test_a_cask_that_has_no_artifacts_is_fine(homebrew: Homebrew) -> None:
    homebrew.write({"casks": {"bare": {}, "editor": {"raw_artifacts": EDITOR}}})
    assert read_casks(homebrew)[0] == cask("bare")


def test_a_missing_file_says_how_to_get_it(homebrew: Homebrew) -> None:
    path = homebrew.write({})
    path.rename(path.with_suffix(".tmp"))
    with pytest.raises(KitrollError, match="no list of its casks in .* yet.* run brew search --cask brew$"):
        read_casks(homebrew)


@pytest.mark.parametrize(
    "data",
    [
        pytest.param([], id="no object"),
        pytest.param({"packages": {}}, id="no casks"),
        pytest.param({"casks": {}}, id="casks is empty"),
        pytest.param({"casks": [{"token": "editor"}]}, id="casks is a list"),
        pytest.param({"casks": {"editor": EDITOR}}, id="a cask is a list"),
        pytest.param({"casks": {"editor": {"artifacts": EDITOR}}}, id="another key"),
        pytest.param({"casks": {"editor": {"raw_artifacts": 1}}}, id="artifacts is a number"),
        pytest.param({"casks": {"editor": {"raw_artifacts": [EDITOR[0]]}}}, id="no steps to remove any cask"),
        pytest.param({"casks": {"editor": {"raw_artifacts": [EDITOR[1]]}}}, id="no cask has an app"),
        pytest.param({"casks": {"editor": {"raw_artifacts": [*EDITOR, [":app", "Editor.app"]]}}}, id="a name as text"),
        pytest.param({"casks": {"editor": {"raw_artifacts": [*EDITOR, [":app", [1]]]}}}, id="a name is a number"),
    ],
)
def test_a_file_in_another_shape_is_an_error(data: object, homebrew: Homebrew) -> None:
    homebrew.write(data)
    with pytest.raises(KitrollError, match="isn't in the format that kitroll knows: .* kitroll needs an update"):
        read_casks(homebrew)


@pytest.mark.parametrize("content", [b"", b'{"casks": {}}', b'{}\n{"casks": {', b"{}\n\xff"])
def test_a_file_that_is_damaged_is_an_error(content: bytes, homebrew: Homebrew) -> None:
    homebrew.write({}).write_bytes(content)
    with pytest.raises(KitrollError, match="If the file is damaged, brew search --cask brew makes"):
        read_casks(homebrew)


def test_a_cask_found_by_both_comes_before_one_found_by_either() -> None:
    casks = [
        cask("a-manager", removes='"~/Library/com.example.editor"'),  # another app's, which names the identifier too
        cask("b-namesake", "Editor"),
        cask("editor", "Editor", removes='"com.example.editor"'),
    ]
    assert find_cask(app("Editor", "com.example.editor"), casks) == "editor"


def test_a_cask_found_by_identifier_comes_before_one_found_by_name() -> None:
    package = cask("package", removes='{":pkgutil": "com.example.editor"}')  # it installs a package, so it names no app
    assert find_cask(app("Editor", "com.example.editor"), [cask("editor", "Editor"), package]) == "package"


@pytest.mark.parametrize("identifier", ["com.example.editor", None])
def test_a_cask_found_only_by_name(identifier: str | None) -> None:
    casks = [cask("editor", "Editor", removes='"com.example.old-name"'), cask("player", "Player")]
    assert find_cask(app("Editor", identifier), casks) == "editor"


def test_no_cask() -> None:
    casks = [cask("editor", "Editor", removes='"com.example.editor"'), cask("player", "Player")]
    assert find_cask(app("Edit", "com.example.edit"), casks) is None
    assert find_cask(app("Edit", None), casks) is None


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ('"com.example.app"', True),
        ('"~/Library/Preferences/com.example.app.plist"', True),
        ('"com.example.app*"', True),
        ('"com.example.app-helper", "com.example.app"', True),
        ('"com.example.app-helper"', False),
        ('"com.example.apps"', False),
        ('"com.example.app_2"', False),
        ('"group.com.example.app"', False),
        ('"my-com.example.app"', False),
        ('"com-example-app"', False),
    ],
)
def test_an_identifier_matches_only_as_a_whole(text: str, found: bool) -> None:
    assert find_cask(app("App", "com.example.app"), [cask("app", removes=text)]) == ("app" if found else None)


def test_of_several_casks_the_plain_one_is_taken_and_then_the_first_by_name() -> None:
    both = [cask(token, "Editor", removes='"com.example.editor"') for token in ("a@beta", "editor@beta", "editor", "z")]
    editor = app("Editor", "com.example.editor")
    for casks in (both, both[::-1]):
        assert find_cask(editor, casks) == "editor"
        assert find_cask(editor, [cask for cask in casks if "@" in cask.token]) == "a@beta"


def test_of_several_casks_that_fit_as_well_the_installed_one_is_taken() -> None:
    """Or an app that Homebrew installed from editor@beta would be saved as editor too."""
    casks = [cask(token, "Editor", removes='"com.example.editor"') for token in ("editor", "editor@beta")]
    manager = cask("manager", removes='"com.example.editor"')
    editor = app("Editor", "com.example.editor")
    assert find_cask(editor, [*casks, manager], ["editor@beta", "manager"]) == "editor@beta"
    # manager names the identifier too, but isn't the app
    assert find_cask(editor, [*casks, manager], ["manager"]) == "editor"


def test_casks_from_taps_come_from_brew_info(homebrew: Homebrew) -> None:
    artifacts = [
        {"app": ["Old.app", {"target": "New.app"}], "target": "/Applications/New.app"},
        {"binary": ["tool"], "target": "/opt/homebrew/bin/tool"},
        {"postflight": None},
        {"uninstall": [{"quit": "com.example.new"}]},
        {"zap": [{"trash": "~/Library/com.example.other"}]},
    ]
    homebrew.info = json.dumps({"formulae": [], "casks": [{"full_token": "you/tap/new", "artifacts": artifacts}]})
    casks = read_tap_casks(homebrew, ["you/tap/new"])
    assert homebrew.asked == ["you/tap/new"]
    assert [(found.token, set(found.apps)) for found in casks] == [("you/tap/new", {"New"})]
    for name, identifier in (("New", None), ("Else", "com.example.new"), ("Else", "com.example.other")):
        assert find_cask(app(name, identifier), casks) == "you/tap/new"
    assert find_cask(app("tool", "com.example.tool"), casks) is None


def test_the_places_of_a_cask_are_what_its_steps_trash_or_delete(homebrew: Homebrew) -> None:
    [editor, bare] = homebrew.casks(
        editor=[
            [":app", ["Editor.app"]],
            [":uninstall", {":quit": "~/.quit", ":delete": "~/.editor", ":script": {":executable": "~/.script"}}],
            [":zap", {":trash": ["~/.editorrc", "~/Library/Application Support/Bücher"], ":rmdir": "~/.example"}],
            [":zap", {":trash": [5, None], ":delete": 5}],
        ],
        bare=[[":app", ["Bare.app"]]],
    )
    assert editor.places == ["~/.editor", "~/.editorrc", "~/Library/Application Support/Bücher"]
    assert bare.places == []


def test_the_places_of_a_cask_from_a_tap(homebrew: Homebrew) -> None:
    steps = [{"quit": "com.example.new", "trash": ["~/.new", "~/Library/Caches/New"], "rmdir": "~/.example"}]
    artifacts = [{"uninstall": [{"delete": "~/.newrc"}]}, {"zap": steps}]
    homebrew.info = json.dumps({"casks": [{"full_token": "you/tap/new", "artifacts": artifacts}]})
    assert read_tap_casks(homebrew, ["you/tap/new"])[0].places == ["~/.newrc", "~/.new"]


@pytest.mark.parametrize(
    ("path", "is_one"),
    [
        ("~/.editor", True),
        ("~/.editor*", True),
        ("~/.config/editor/config.toml", True),
        ("~/Library/Application Support/Editor", True),
        ("~/Library/Application Support/com.example.editor*", True),
        ("~/Library/Application Support/Example/Editor 2.5", True),
        # An app with such a word in its name
        ("~/Library/Application Support/Logs of Example", True),
        ("~/Library/Application Support/Blog", True),
        ("~/.cacher", True),
        ("~/Library/Preferences/Editor", True),
        ("~/Library/Preferences/editor.ini", True),
        # Property lists, by their name or perhaps
        ("~/Library/Preferences/com.example.editor.plist", False),
        ("~/Library/Preferences/com.example.editor*.plist", False),
        ("~/Library/Preferences/com.example.editor.plist.lockfile", False),
        ("~/Library/Preferences/com.example.editor*", False),
        ("~/Library/Preferences/ByHost/com.example.editor.*", False),
        # Caches, logs, programs and data
        ("~/.cache/editor", False),
        ("~/.editor/editor.log", False),
        ("~/.local/bin/editor", False),
        ("~/.local/share/editor", False),
        ("~/Library/Application Support/Caches/editor-updater", False),
        ("~/Library/Application Support/Editor/Logs", False),
        ("~/Library/Application Support/Editor/*.log*", False),
        # macOS's own, what reports crashes, and another app's
        ("~/Library/Application Support/com.apple.sharedfilelist/recent/com.example.editor.sfl*", False),
        ("~/Library/Application Support/FileProvider/com.example.editor", False),
        ("~/Library/Application Support/CloudDocs/session/containers/iCloud.com.example.editor", False),
        ("~/Library/Application Support/CrashReporter/Editor_*.plist", False),
        ("~/Library/Application Support/com.crashlytics/com.example.editor", False),
        ("~/Library/Application Support/com.bugsnag.Bugsnag/com.example.editor", False),
        ("~/Library/Application Support/bugsnag-shared-com.example.editor", False),
        ("~/Library/Application Support/Browser/NativeMessagingHosts/com.example.editor.json", False),
        # The rest of the Library, the rest of the home folder, and what isn't in it
        ("~/Library/Caches/com.example.editor", False),
        ("~/Library/Logs/Editor", False),
        ("~/Library/Saved Application State/com.example.editor.savedState", False),
        ("~/Library/HTTPStorages/com.example.editor.binarycookies", False),
        ("~/Library/WebKit/com.example.editor", False),
        ("~/Library/Containers/com.example.editor", False),
        ("~/Library/Group Containers/group.com.example.editor", False),
        ("~/Documents/Editor", False),
        ("/Library/Application Support/Editor", False),
        ("/Users/Shared/.editor", False),
    ],
)
def test_only_where_settings_can_be_is_a_place(path: str, is_one: bool) -> None:
    assert cask("editor", removes=json.dumps({":trash": [path]})).places == ([path] if is_one else [])


def test_without_casks_from_taps_homebrew_isnt_asked(homebrew: Homebrew) -> None:
    assert read_tap_casks(homebrew, []) == [] and homebrew.asked == []


@pytest.mark.parametrize(
    "info", ["", "[]", '{"casks": [{"token": "new"}]}', '{"casks": [{"artifacts": [{"app": 1}]}]}']
)
def test_brew_info_in_another_format_is_an_error(info: str, homebrew: Homebrew) -> None:
    homebrew.info = info
    with pytest.raises(KitrollError, match="brew info printed about casks isn't in the format"):
        read_tap_casks(homebrew, ["you/tap/new"])
