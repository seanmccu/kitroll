"""An app's own export and import, through the commands in kitroll.toml. The apps are made up, and the commands are real
ones that only touch files in the test's own home folder."""

import json
import shutil
import stat
import tomllib
from collections.abc import Callable, Sequence
from pathlib import Path

import pytest
from bundles import install

from kitroll import app_commands, approved
from kitroll.app_commands import AppCommands
from kitroll.compare import INTERRUPTED, Comparison, compare, gaps, still_waiting, store
from kitroll.errors import KitrollError
from kitroll.machine_file import App, MachineFile
from kitroll.parts import Place, Step
from kitroll.runner import SubprocessRunner

VIEWER, EDITOR = "com.example.viewer", "com.example.editor"
EXPORT = f"export {VIEWER}"
# An app that keeps its settings in a file of its own, and copies that
PAIR = App(save='cp made-up.db "$KITROLL_FILE"', restore='cp "$KITROLL_FILE" made-up.db')
UNSURE = "kitroll can't tell whether it worked:"
SETTINGS = b"made-up-value\x00\xff"  # what an app writes needs to be no text


class Mac:
    """A Mac with an app that has commands. home is the user's home folder, and where a command runs."""

    def __init__(self, home: Path, applications: Path) -> None:
        self.home, self.applications = home, applications
        self.folder = home / "machines/desktop"
        self.saved = self.folder / f"data/{VIEWER}/export"
        self.approvals = home / "approved.json"
        self.apps = {VIEWER: PAIR}
        self.skip: tuple[str, ...] = ()

    def part(self) -> AppCommands:
        return AppCommands(self.home, SubprocessRunner(), MachineFile(skip=self.skip, apps=self.apps), self.approvals)

    def approve(self) -> None:
        approved.add(self.approvals, self.part().commands())

    def look(self) -> Comparison:
        (found,) = compare([self.part()], self.folder, self.skip, {})
        return found

    def save(self) -> dict[str, str]:
        """Save this Mac to its folder, and return what waits."""
        found = [self.look()]
        store(found, self.folder)
        return still_waiting(found)

    def restore(self) -> dict[str, KitrollError | None]:
        """Restore the folder, and return what came of each item."""
        found = self.look()
        items = [change.saved for change in found.differences if change.saved and not change.step]
        assert found.part.to_close(items) == ()
        return {result.name: result.problem for result in found.part.restore(items)}


@pytest.fixture
def mac(tmp_path: Path, applications: Path) -> Mac:
    """The app is there, with settings, and its commands were approved."""
    mac = Mac(tmp_path, applications)
    mac.folder.mkdir(parents=True)
    install(applications, "Viewer", VIEWER)
    (tmp_path / "made-up.db").write_bytes(SETTINGS)
    mac.approve()
    return mac


def test_what_an_app_exports_is_saved_as_it_is_and_a_second_save_finds_nothing(
    mac: Mac, logged: Callable[[], str]
) -> None:
    assert mac.save() == {}
    assert mac.saved.read_bytes() == SETTINGS and mac.saved.stat().st_mode & 0o777 == 0o644
    again = mac.look()
    assert again.differences == () and gaps([again], ()) == {}
    # An item says nothing of what is in it
    (item,) = again.saved
    assert item.name == EXPORT and item.shown == "" and "made-up" not in repr(item)
    log = logged()
    assert f"{EXPORT}: running its save command\n" in log and "ran /bin/sh -c ***: exit 0" in log
    assert "made-up" not in log and "KITROLL_FILE" not in log


def test_a_restore_gives_the_app_what_was_saved_and_a_second_one_finds_nothing(mac: Mac) -> None:
    mac.save()
    (mac.home / "made-up.db").write_bytes(b"other")
    assert mac.restore() == {EXPORT: None}
    assert (mac.home / "made-up.db").read_bytes() == SETTINGS
    assert mac.look().differences == ()


@pytest.mark.parametrize("what", ["save", "restore"])
def test_a_command_gets_a_file_in_a_folder_that_only_the_user_can_read_and_that_goes(what: str, mac: Mac) -> None:
    mac.save()
    note = 'echo "$KITROLL_FILE" > where; stat -f %Lp "$(dirname "$KITROLL_FILE")" > mode 2>/dev/null || '
    note += 'stat -c %a "$(dirname "$KITROLL_FILE")" > mode; pwd > here; '
    # It leaves something next to the file too, and breaks its copy
    note += 'touch "$KITROLL_FILE.json"; '
    save, restore = f'{note}cp made-up.db "$KITROLL_FILE"', f'{note}{PAIR.restore}; echo broken > "$KITROLL_FILE"'
    mac.apps = {VIEWER: App(save=save if what == "save" else PAIR.save, restore=restore)}
    mac.approve()
    (mac.home / "made-up.db").write_bytes(b"other")
    if what == "save":
        mac.save()
    else:
        assert mac.restore() == {EXPORT: None}
    file = Path((mac.home / "where").read_text().strip())
    assert file.is_absolute() and not file.is_relative_to(mac.folder) and not file.parent.exists()
    assert (mac.home / "mode").read_text() == "700\n"
    assert Path((mac.home / "here").read_text().strip()).samefile(mac.home)
    assert mac.saved.read_bytes() == (b"other" if what == "save" else SETTINGS)


@pytest.mark.parametrize(
    ("save", "why"),
    [
        ("echo made-up-output; echo made-up-problem >&2; exit 3", "its save command failed (exit 3)"),
        ("made-up-program", "its save command failed (exit 127)"),
        ("true", "its save command left nothing in $KITROLL_FILE"),
        (': > "$KITROLL_FILE"', "its save command left nothing in $KITROLL_FILE"),
        ('mkdir "$KITROLL_FILE"', "its save command left nothing in $KITROLL_FILE"),
    ],
)
def test_an_export_that_fails_leaves_what_was_saved_and_the_other_apps_go_on(
    save: str, why: str, mac: Mac, logged: Callable[[], str]
) -> None:
    assert mac.save() == {}
    install(mac.applications, "Editor", EDITOR)
    (mac.home / "editor.db").write_text("made-up-text")
    mac.apps = {
        VIEWER: App(save=save, restore="true"),
        EDITOR: App(save='cp editor.db "$KITROLL_FILE"', restore="true"),
    }
    mac.approve()
    assert mac.save() == {EXPORT: why}
    assert mac.saved.read_bytes() == SETTINGS and (mac.folder / f"data/{EDITOR}/export").read_text() == "made-up-text"
    # Before the first save of one, status names it
    mac.saved.unlink()
    assert gaps([mac.look()], ()) == {EXPORT: why}
    assert "made-up" not in logged()


def test_a_command_that_takes_too_long_is_stopped_and_the_reason_says_where_to_look(
    mac: Mac, monkeypatch: pytest.MonkeyPatch, logged: Callable[[], str]
) -> None:
    mac.save()
    monkeypatch.setattr(app_commands, "SECONDS", 0.2)
    mac.apps = {VIEWER: App(save="sleep 60; echo made-up", restore="sleep 60; echo made-up")}
    mac.approve()
    (why,) = mac.save().values()
    assert why.startswith("its save command took longer than 0.2 s. macOS can be asking on this Mac's screen")
    assert "System Settings > Privacy & Security > Automation" in why
    (problem,) = mac.restore().values()
    assert str(problem).startswith("its restore command took longer than 0.2 s. macOS can be asking")
    assert str(problem).endswith(f". To import it by hand, the file is {mac.saved}")
    assert "made-up" not in logged() and mac.saved.read_bytes() == SETTINGS


def test_an_import_that_fails_says_where_the_file_is_and_shows_only_errors(mac: Mac, logged: Callable[[], str]) -> None:
    mac.save()
    mac.apps = {
        VIEWER: App(save="echo x > $KITROLL_FILE", restore='cat "$KITROLL_FILE"; echo made-up-problem >&2; exit 1')
    }
    mac.approve()
    (problem,) = mac.restore().values()
    assert str(problem) == f"its restore command failed (exit 1). To import it by hand, the file is {mac.saved}"
    assert problem and problem.unlogged == ":\nmade-up-problem"
    mac.apps = {VIEWER: App(save="echo x > $KITROLL_FILE", restore='cat "$KITROLL_FILE"; exit 1')}
    mac.approve()
    (problem,) = mac.restore().values()
    assert problem and problem.unlogged == ""  # what it printed can be a part of the file
    assert "made-up" not in logged()


@pytest.mark.parametrize(
    ("save", "restore", "why"),
    [
        (PAIR.save, "true", "the app still exports what it did before"),
        # While a question of the app's is on the screen, its export can be empty too
        (f"test ! -e asked && {PAIR.save}", "touch asked", f"{UNSURE} its save command failed (exit 1)"),
        (f"test -e asked || {PAIR.save}", "touch asked", f"{UNSURE} its save command left nothing in $KITROLL_FILE"),
        ("echo made-up-problem >&2; false", PAIR.restore, f"{UNSURE} its save command failed (exit 1)"),
    ],
)
def test_an_import_that_reports_no_error_counts_only_if_the_app_exports_something_else_after_it(
    save: str, restore: str, why: str, mac: Mac, logged: Callable[[], str]
) -> None:
    mac.save()
    mac.apps = {VIEWER: App(save=save, restore=restore)}
    mac.approve()
    (mac.home / "made-up.db").write_bytes(b"other")
    (problem,) = mac.restore().values()
    says = f"its restore command reported no error, but {why}. To import it by hand, the file is {mac.saved}"
    assert str(problem) == says and "made-up" not in logged()
    assert problem and problem.unlogged == (":\nmade-up-problem" if "problem" in save else "")


@pytest.mark.parametrize("restore", ["false", "true"])  # the second one reports no error, and imports nothing
def test_an_import_that_failed_is_left_to_a_person_as_long_as_it_would_fail_again(restore: str, mac: Mac) -> None:
    mac.apps = {VIEWER: App(save=PAIR.save, restore=restore)}
    mac.approve()
    mac.save()
    (mac.home / "made-up.db").write_bytes(b"other")
    (problem,) = mac.restore().values()
    (item,) = mac.look().saved

    def to_do(why: str) -> Step | None:
        part = mac.part()
        part.load(mac.folder)
        return part.to_do([(item, why)]).get(EXPORT)

    about = f"in the app itself, since kitroll couldn't. The file is {mac.saved}"
    assert to_do(str(problem)) == Step("import the settings of Viewer", about, Place("Viewer", VIEWER, app=True))
    # None of these says that an import failed
    for why in ("", INTERRUPTED, app_commands.NOT_APPROVED, app_commands.NOT_HERE, "taken from laptop"):
        assert to_do(why) is None
    # With another command it may work, once somebody has approved that
    mac.apps = {VIEWER: PAIR}
    assert to_do(str(problem)) is None
    mac.apps = {VIEWER: App(save=PAIR.save, restore=restore)}
    shutil.rmtree(mac.applications / "Viewer.app")
    assert to_do(str(problem)) is None


def test_an_import_runs_also_if_the_app_has_nothing_to_export_yet(mac: Mac) -> None:
    """As on a new Mac, where the app was never opened."""
    mac.save()
    (mac.home / "made-up.db").unlink()
    assert mac.look().waiting == {EXPORT: "its save command failed (exit 1)"}
    assert mac.restore() == {EXPORT: None}
    assert (mac.home / "made-up.db").read_bytes() == SETTINGS


@pytest.mark.parametrize(
    "changed", [App(save="touch ran", restore=PAIR.restore), App(save=PAIR.save, restore="touch ran")]
)
def test_a_command_that_wasnt_approved_never_runs(changed: App, mac: Mac) -> None:
    mac.save()
    (mac.home / "made-up.db").write_bytes(b"other")
    mac.apps = {VIEWER: changed}
    why = app_commands.NOT_APPROVED
    assert mac.look().waiting == {EXPORT: why}
    assert {name: str(problem) for name, problem in mac.restore().items()} == {EXPORT: why}
    assert mac.save() == {EXPORT: why} and mac.saved.read_bytes() == SETTINGS
    mac.saved.unlink()
    assert gaps([mac.look()], ()) == {EXPORT: why}
    assert not (mac.home / "ran").exists() and (mac.home / "made-up.db").read_bytes() == b"other"


def test_nothing_runs_for_an_app_that_isnt_here(mac: Mac) -> None:
    mac.save()
    (mac.applications / "Viewer.app").rename(mac.home / "Viewer.app")
    mac.apps = {VIEWER: App(save="touch ran", restore="touch ran")}
    mac.approve()
    assert {name: str(problem) for name, problem in mac.restore().items()} == {EXPORT: "the app isn't in /Applications"}
    # As for every app that was removed, what was saved of it goes with the next save
    assert mac.save() == {} and not mac.saved.exists()
    assert gaps([mac.look()], ()) == {EXPORT: "it has commands in kitroll.toml, and the app isn't in /Applications"}
    assert not (mac.home / "ran").exists()


def test_an_app_that_the_same_restore_installs_gets_its_settings(mac: Mac) -> None:
    mac.save()
    (mac.home / "made-up.db").unlink()
    (mac.applications / "Viewer.app").rename(mac.home / "Viewer.app")
    found = mac.look()
    (mac.home / "Viewer.app").rename(mac.applications / "Viewer.app")  # as Homebrew does, before this part's turn
    assert [result.problem for result in found.part.restore(found.saved)] == [None]
    assert (mac.home / "made-up.db").read_bytes() == SETTINGS


def test_an_export_without_commands_is_left_to_a_person(mac: Mac) -> None:
    mac.save()
    mac.apps = {VIEWER: App(download="https://example.com")}
    found = mac.look()
    (change,) = found.differences
    first = f'add save and restore under [app."{VIEWER}"]'
    assert change.step and change.step.text == f"{first} in kitroll.toml"
    assert change.saved and found.part.needs_first(change.saved) == first
    assert mac.save() == {} and not mac.saved.exists()  # and a save takes it for something that is gone
    mac.apps = {VIEWER: PAIR}
    mac.save()
    (item,) = mac.part().load(mac.folder)
    assert item.step is None and mac.part().needs_first(item) is None


def test_skip_leaves_the_commands_out(mac: Mac) -> None:
    mac.save()
    mac.skip = (EXPORT,)
    mac.apps = {VIEWER: App(save="touch ran", restore="touch ran")}
    mac.approve()
    assert mac.part().commands() == {}
    assert mac.save() == {} and not mac.saved.exists() and not (mac.home / "ran").exists()
    assert mac.part().gaps() == {}


@pytest.mark.parametrize("link", ["export", ""])
def test_a_link_in_the_settings_repo_is_refused(link: str, mac: Mac) -> None:
    """Or taking it from another Mac would copy a file of this one to the repo."""
    private = mac.home / "private"
    private.mkdir()
    (private / "export").write_text("made-up-secret")
    (mac.saved.parent if link else mac.folder / "data").mkdir(parents=True)
    (mac.saved.parent / link).symlink_to(private / link)
    with pytest.raises(KitrollError, match="kitroll doesn't take a link. Remove it from the settings repo"):
        mac.part().load(mac.folder)


def test_what_other_parts_have_in_data_stays(mac: Mac) -> None:
    others = [mac.folder / name for name in (f"data/{VIEWER}.plist", "data/com.apple.dock/tiles.plist")]
    for path in others:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x")
    mac.save()
    mac.apps = {}
    mac.save()
    assert all(path.exists() for path in others) and not mac.saved.exists()


def test_a_date_in_an_export_can_be_taken_out_by_the_command(mac: Mac) -> None:
    """The example in docs/app-settings.md."""
    lines: Sequence[str] = ('{"theme": "dark",', ' "zoom": 1.5,', ' "exportedAt": "\'$(date +%s)$RANDOM$$\'"', "}")
    viewer = mac.home / "bin/viewer"
    viewer.parent.mkdir()
    viewer.write_text("#!/bin/sh\nprintf '%s\\n' " + " ".join(f"'{line}'" for line in lines) + ' > "$2"\n')
    viewer.chmod(viewer.stat().st_mode | stat.S_IXUSR)
    docs = (Path(__file__).resolve().parents[1] / "docs/app-settings.md").read_text(encoding="utf-8")
    (example,) = (line for line in docs.splitlines() if "exportedAt" in line and line.startswith("save = "))
    save = example.removeprefix("save = '''").removesuffix("'''").replace("viewer --export", f"{viewer} --export")
    mac.apps = {VIEWER: App(save=save, restore="true")}
    mac.approve()
    mac.save()
    assert json.loads(mac.saved.read_text()) == {"theme": "dark", "zoom": 1.5}
    assert mac.look().differences == ()


# The app's own command, as far as it was seen in a VM: each export has another ID, and its file is there only a moment
# later. An import asks on the screen. If nobody answers, it ends with 0 all the same. So does an export then,
# which writes nothing. What it does after an answer wasn't seen
BTTCLI = """#!/bin/sh
case "$1" in
export_preset)
    [ -e asking ] && exit
    { echo '{'
      echo '  "BTTGeneralSettings" : {'
      echo '    "BTTDidRegisterForUpdateStats" : "'$$'",'
      echo '    "BTTNumberOfStarts" : '$$
      echo '  },'
      echo '  "BTTPresetUUID" : "'$$'",'
      cat triggers; } > late
    echo "${3#outputPath=}" > where ;;
import_preset)
    case "$(cat answer)" in
    Import) sed -n '/"BTTPresetContent"/,$p' "${2#path=}" > triggers ;;
    nobody) touch asking ;;
    esac ;;
esac
"""
SLEEP = '#!/bin/sh\n[ ! -e late ] || mv late "$(cat where)"\n'  # that moment, without waiting for it


@pytest.mark.parametrize(("answer", "works"), [("Import", True), ("Cancel", False), ("nobody", False)])
def test_the_pair_for_bettertouchtool_in_the_docs(mac: Mac, answer: str, works: bool) -> None:
    """A second save finds nothing, and an import fails if nothing was imported. The real app can be on this Mac, so its
    command must never run here."""
    (mac.home / "bin").mkdir()
    for name, text in (("bttcli", BTTCLI), ("sleep", SLEEP)):
        program = mac.home / "bin" / name
        program.write_text(text)
        program.chmod(program.stat().st_mode | stat.S_IXUSR)
    docs = (Path(__file__).resolve().parents[1] / "docs/app-settings.md").read_text(encoding="utf-8")
    (table,) = (part for part in docs.split("```") if part.startswith('toml\n[app."com.hegenberg.BetterTouchTool"]'))
    (pair,) = tomllib.loads(table.removeprefix("toml\n"))["app"].values()
    real = "/Applications/BetterTouchTool.app/Contents/SharedSupport/bin:"
    save, restore = (pair[what].replace(real, f"{program.parent}:") for what in ("save", "restore"))
    assert all(
        command.count(f"{program.parent}:") == 1 and "/Applications" not in command for command in (save, restore)
    )
    mac.apps = {VIEWER: App(save=save, restore=restore)}
    mac.approve()

    triggers = mac.home / "triggers"
    triggers.write_text(chosen := '  "BTTPresetContent": [\n    "made-up trigger"\n  ]\n}\n')
    mac.save()
    saved = json.loads(mac.saved.read_text())
    assert saved == {"BTTGeneralSettings": {}, "BTTPresetContent": ["made-up trigger"]}
    assert mac.look().differences == ()
    triggers.write_text(other := chosen.replace("made-up", "another"))
    (mac.home / "answer").write_text(answer)
    (problem,) = mac.restore().values()
    assert (problem is None) == works and triggers.read_text() == (chosen if works else other)
