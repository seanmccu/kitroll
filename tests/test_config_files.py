"""Config files: what is read, written, stored and refused. With real files, in throwaway home folders."""

from pathlib import Path

import pytest
from shelf import keep_nothing

from kitroll.compare import compare, gaps, restore, still_waiting, store
from kitroll.config_files import WELL_KNOWN, ConfigFiles
from kitroll.errors import KitrollError, SettingsError
from kitroll.parts import Result

VS_CODE = "Library/Application Support/Code/User/settings.json"
# As they are, whatever is in them: no line end at the end, Windows line ends, and bytes that aren't text
CONTENTS = {".zprofile": b"export A=1", VS_CODE: b"{}\r\n", ".config/tool/data": bytes(range(256))}


def write(home: Path, name: str, data: bytes = b"x", mode: int = 0o644) -> Path:
    path = home / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    path.chmod(mode)
    return path


def new_home(tmp_path: Path, name: str) -> Path:
    home = tmp_path / name
    home.mkdir()
    return home


def mode(path: Path) -> int:
    return path.stat().st_mode & 0o777


def test_files_saved_from_one_home_come_back_in_a_clean_one(tmp_path: Path) -> None:
    old, new, folder = new_home(tmp_path, "old"), new_home(tmp_path, "new"), tmp_path / "desktop"
    for name, data in CONTENTS.items():
        write(old, name, data)
    write(old, ".local/bin/tool", b"#!/bin/sh\n", 0o755)
    names = [*CONTENTS, ".local/bin/tool"]
    store(compare([ConfigFiles(old, names)], folder, [], {}), folder)
    assert (folder / "files" / VS_CODE).read_bytes() == CONTENTS[VS_CODE]  # laid out as in the home folder

    part, waiting, results = ConfigFiles(new, names), tmp_path / "waiting.json", list[Result]()
    restore(compare([part], folder, [], None), waiting, keep_nothing, results.append)
    assert results == [Result(f"file {name}") for name in sorted(names)]
    assert all((new / name).read_bytes() == data for name, data in CONTENTS.items())
    assert mode(new / ".local/bin/tool") == 0o755 and mode(new / ".zprofile") == 0o644
    (left,) = compare([part], folder, [], {})
    assert left.differences == () and still_waiting([left]) == {}


def test_a_file_that_only_changed_whether_it_can_be_run_differs(tmp_path: Path) -> None:
    home, folder = new_home(tmp_path, "home"), tmp_path / "desktop"
    part = ConfigFiles(home, [".local/bin/tool"])
    path = write(home, ".local/bin/tool")
    part.store(folder, part.read())
    path.chmod(0o755)
    (comparison,) = compare([part], folder, [], {})
    assert [difference.name for difference in comparison.differences] == ["file .local/bin/tool"]


@pytest.mark.parametrize(("before", "executable", "after"), [(0o600, False, 0o600), (0o640, True, 0o750)])
def test_a_file_keeps_who_may_read_it(before: int, executable: bool, after: int, tmp_path: Path) -> None:
    old, new, folder = new_home(tmp_path, "old"), new_home(tmp_path, "new"), tmp_path / "desktop"
    write(old, ".profile", b"new", 0o755 if executable else 0o644)
    path = write(new, ".profile", b"old", before)
    ConfigFiles(old, [".profile"]).store(folder, ConfigFiles(old, [".profile"]).read())
    part = ConfigFiles(new, [".profile"])
    assert list(part.restore(part.load(folder))) == [Result("file .profile")]
    assert path.read_bytes() == b"new" and mode(path) == after


def test_a_link_stays_a_link(tmp_path: Path) -> None:
    home, folder = new_home(tmp_path, "home"), tmp_path / "desktop"
    real = write(home, "dotfiles/zprofile", b"old")
    (home / ".zprofile").symlink_to(real)
    part = ConfigFiles(home, [".zprofile"])
    part.store(folder, part.read())
    assert not (folder / "files/.zprofile").is_symlink()
    real.write_bytes(b"changed")
    list(part.restore(part.load(folder)))
    assert (home / ".zprofile").is_symlink() and real.read_bytes() == b"old"


def test_one_file_that_cant_be_written_doesnt_stop_the_others(tmp_path: Path) -> None:
    old, new, folder = new_home(tmp_path, "old"), new_home(tmp_path, "new"), tmp_path / "desktop"
    names = [".config/a", ".zprofile"]
    for name in names:
        write(old, name)
    ConfigFiles(old, names).store(folder, ConfigFiles(old, names).read())
    write(new, ".config", b"a file, where a folder has to be")
    part = ConfigFiles(new, names)
    failed, done = part.restore(part.load(folder))
    assert failed.name == "file .config/a" and str(failed.problem).startswith("it can't be written: ")
    assert done == Result("file .zprofile") and (new / ".zprofile").exists()


def test_a_file_that_is_there_and_cant_be_read_isnt_taken_for_one_that_is_gone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home, folder = new_home(tmp_path, "home"), tmp_path / "desktop"
    part = ConfigFiles(home, [".zprofile", ".gone", ".zprofile/x"])
    write(home, ".zprofile")
    assert [item.name for item in part.read()] == ["file .zprofile"]
    part.store(folder, part.read())

    def refuse(path: Path) -> bytes:
        raise PermissionError(13, "Permission denied", str(path))

    with monkeypatch.context() as patch:
        patch.setattr(Path, "read_bytes", refuse)
        with pytest.raises(PermissionError):
            part.read()
    assert [item.name for item in part.load(folder)] == ["file .zprofile"]


def test_storing_leaves_only_the_items_in_the_folder(tmp_path: Path) -> None:
    home, folder = new_home(tmp_path, "home"), tmp_path / "desktop"
    for name in (".a/b/c", ".d", ".e"):
        write(home, name)
    before = ConfigFiles(home, [".a/b/c", ".d", ".e"])
    before.store(folder, before.read())
    write(folder, "files/.a/.DS_Store")
    write(folder, "kitroll.toml")
    assert [item.name for item in before.load(folder)] == ["file .a/b/c", "file .d", "file .e"]
    # A folder becomes a file, and a file a folder
    (home / ".a/b/c").unlink()
    (home / ".a/b").rmdir()
    (home / ".a").rmdir()
    (home / ".d").unlink()
    write(home, ".a")
    write(home, ".d/x")
    after = ConfigFiles(home, [".a", ".d/x"])
    after.store(folder, after.read())
    kept = sorted(path.relative_to(folder).as_posix() for path in folder.rglob("*") if path.is_file())
    assert kept == ["files/.a", "files/.d/x", "kitroll.toml"]
    after.store(folder, [])
    assert [path.name for path in folder.iterdir()] == ["kitroll.toml"] and after.load(folder) == []


@pytest.mark.parametrize(
    ("name", "why"),
    [
        (".ssh/id_ed25519", "it may hold a secret"),
        (".netrc", "it may hold a secret"),
        ("projects/app/.env", "it may hold a secret"),
        (".config/tool/API-Token.txt", "it may hold a secret"),
        (".claude/CLAUDE.md", "memloft syncs it, and two tools can't both write one file"),
        (".claude/projects/x/memory/note.md", "memloft syncs it, and two tools can't both write one file"),
        (".claude/skills/x/SKILL.md", "memloft syncs it, and two tools can't both write one file"),
        (".claude/rules/a/b.md", "memloft syncs it, and two tools can't both write one file"),
        (".kitroll/config.toml", "it is kitroll's own, and each Mac has its own"),
        (".config", "it is a folder. List the files in it that you want to keep"),
        ("", "write it as a path in the home folder"),
        ("/etc/hosts", "write it as a path in the home folder"),
        ("~/.zprofile", "write it as a path in the home folder"),
        ("../other/.zprofile", "write it as a path in the home folder"),
        ("./.zprofile", "write it as a path in the home folder"),
    ],
)
def test_what_is_refused_says_why(name: str, why: str, tmp_path: Path) -> None:
    (tmp_path / ".config").mkdir()
    with pytest.raises(SettingsError) as error:
        ConfigFiles(tmp_path, [".zprofile", name, ".gnupg/x"])
    first, second = error.value.problems  # all of them at once
    assert first.startswith(f"files in kitroll.toml: {name}: {why}")
    assert second == "files in kitroll.toml: .gnupg/x: it may hold a secret"


@pytest.mark.parametrize(
    "name",
    [
        ".pgpass",
        ".my.cnf",
        ".mylogin.cnf",
        ".envrc",
        "projects/app/.envrc",
        ".curlrc",
        ".wgetrc",
        ".terraformrc",
        ".zsh_history",
        ".bash_history",
        ".local/share/fish/fish_history",
        ".zsh_sessions/made-up.history",
        ".histfile",
        ".zhistory",
        ".config/rclone/rclone.conf",
        ".rclone.conf",
        ".config/glab-cli/config.yml",
        "Library/Application Support/glab-cli/config.yml",
        ".config/gcloud/configurations/config_default",
        ".config/op/config",
        ".m2/settings.xml",
        ".m2/settings-security.xml",
        ".gradle/gradle.properties",
        "Library/Keychains/login.keychain-db",
        "Library/Cookies/Cookies.binarycookies",
    ],
)
def test_a_file_that_usually_holds_a_secret_is_refused(name: str, tmp_path: Path) -> None:
    with pytest.raises(SettingsError, match="it may hold a secret"):
        ConfigFiles(tmp_path, [name])


def test_what_people_keep_can_be_listed(tmp_path: Path) -> None:
    others = [
        ".config/atuin/config.toml",
        ".config/fish/functions/clean_history.fish",
        ".config/gh/config.yml",
        ".config/direnv/direnvrc",
        ".local/bin/clean_history",
        ".myclirc",
        ".psqlrc",
        "Library/KeyBindings/DefaultKeyBinding.dict",
        "projects/app/gradle.properties",
    ]
    ConfigFiles(tmp_path, [*WELL_KNOWN, *others])


@pytest.mark.parametrize(
    ("link", "target", "why"),
    [
        ("netrc", ".netrc", "it leads to .netrc: it may hold a secret"),
        ("notes", "netrc", "it leads to .netrc: it may hold a secret"),  # a link to a link
        ("keys", ".ssh", "it leads to .ssh/config: it may hold a secret"),  # a folder on the way
        ("away", "../elsewhere/.netrc", "it leads to .netrc: it may hold a secret"),
        (".zprofile", ".kitroll/repo/x", "it leads to .kitroll/repo/x: it is kitroll's own, and each Mac has its own"),
    ],
)
def test_a_link_is_refused_for_where_it_leads(link: str, target: str, why: str, tmp_path: Path) -> None:
    home = new_home(tmp_path, "home")
    for name in (".netrc", ".ssh/config", "../elsewhere/.netrc", ".kitroll/repo/x"):
        write(home, name)
    if target == "netrc":
        (home / "netrc").symlink_to(".netrc")
    (home / link).symlink_to(target)
    name = f"{link}/config" if link == "keys" else link
    with pytest.raises(SettingsError) as error:
        ConfigFiles(home, [name])
    assert error.value.problems == (f"files in kitroll.toml: {name}: {why}",)


def test_claude_codes_settings_can_be_listed(tmp_path: Path) -> None:
    write(tmp_path, ".claude/settings.json")
    assert [item.name for item in ConfigFiles(tmp_path, [".claude/settings.json"]).read()]


def test_a_file_that_somebody_else_put_in_the_folder_is_checked_too(tmp_path: Path) -> None:
    home, folder = new_home(tmp_path, "home"), tmp_path / "desktop"
    refused = write(folder, "files/.ssh/id_rsa")
    with pytest.raises(KitrollError, match=r"id_rsa: kitroll doesn't take this file: it may hold a secret\. Remove it"):
        ConfigFiles(home, []).load(folder)
    refused.unlink()
    (folder / "files/.zprofile").symlink_to("/etc/hosts")
    with pytest.raises(KitrollError, match=r"\.zprofile: kitroll doesn't take this file: it is a link"):
        ConfigFiles(home, []).load(folder)


def test_gaps_are_well_known_files_and_listed_ones_that_arent_there(tmp_path: Path) -> None:
    for name in (".zprofile", ".gitconfig", ".vimrc", ".unknown"):
        write(tmp_path, name)
    part = ConfigFiles(tmp_path, [".zprofile", ".zprofle"])
    assert part.gaps() == {
        "file .zprofle": "it is under files in kitroll.toml, and isn't on this Mac",
        "file .gitconfig": "to keep it, add it to files in kitroll.toml",
        "file .vimrc": "to keep it, add it to files in kitroll.toml",
    }
    found = gaps(compare([part], tmp_path / "desktop", [], {}), ["file .vimrc"])
    assert found.keys() == {"file .zprofle", "file .gitconfig"}


def test_a_file_in_the_folder_that_isnt_listed_is_left_to_a_person(tmp_path: Path) -> None:
    folder = tmp_path / "desktop"
    for name in (".zprofile", ".vimrc"):
        write(folder, f"files/{name}")
    steps = {item.name: item.step and item.step.todo for item in ConfigFiles(tmp_path, [".vimrc"]).load(folder)}
    assert steps == {"file .vimrc": None, "file .zprofile": 'add ".zprofile" to files in kitroll.toml'}


def test_a_file_from_another_mac_has_to_be_listed_first(tmp_path: Path) -> None:
    home, other = new_home(tmp_path, "home"), tmp_path / "desktop"
    for name in (".zprofile", 'notes "old"', "plain"):
        write(other, f"files/{name}")
    part = ConfigFiles(home, [".zprofile"])
    assert {item.name: part.needs_first(item) for item in part.load(other)} == {
        "file .zprofile": None,
        'file notes "old"': r'add "notes \"old\"" to files',
        "file plain": 'add "plain" to files',
    }
