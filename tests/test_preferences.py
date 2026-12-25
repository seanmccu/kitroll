"""Reading and writing macOS's settings, with a fake defaults that has them in a throwaway home folder."""

import plistlib
from collections.abc import Callable, Sequence
from datetime import datetime
from pathlib import Path

import pytest
from defaults import Defaults, to_xml

from kitroll import preferences
from kitroll.errors import KitrollError
from kitroll.preferences import Protected, can_write, read, write
from kitroll.runner import Completed, SubprocessRunner

EDITOR = "com.example.editor"
VALUES = {
    "bool": True,
    "int": 1,
    "float": 1.0,
    "text": "a <b> & ü\r\n",
    "escape": "\x1b[25~",  # which XML can't have
    "bytes": b"\x00\x01",
    "date": datetime(2026, 12, 23, 1, 2, 3),
    "list": [1, 1.5, False, "x"],
    "dictionary": {"in it": {"deeper": [b"x"]}, "empty": {}},
}


@pytest.fixture
def account(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The home folder that defaults uses. It isn't the one in HOME, as in the live test."""
    monkeypatch.setattr(preferences, "HOME", tmp_path / "account")
    return tmp_path / "account"


@pytest.fixture
def defaults(account: Path) -> Defaults:
    return Defaults(account)


@pytest.mark.parametrize("this_mac_only", [False, True])
@pytest.mark.parametrize("domain", [EDITOR, "NSGlobalDomain"])
def test_every_type_comes_back_as_it_was_written(defaults: Defaults, domain: str, this_mac_only: bool) -> None:
    write(defaults, domain, VALUES, this_mac_only=this_mac_only)
    found = read(defaults, domain, this_mac_only=this_mac_only)
    assert found == VALUES
    assert [type(found[name]) for name in VALUES] == [type(value) for value in VALUES.values()]  # True == 1 == 1.0
    assert read(defaults, domain, this_mac_only=not this_mac_only) == {}


@pytest.mark.parametrize("this_mac_only", [False, True])
def test_a_write_leaves_the_other_settings_alone(defaults: Defaults, this_mac_only: bool) -> None:
    defaults.set(EDITOR, {"theme": "dark", "size": 12}, this_mac_only=this_mac_only)
    write(defaults, EDITOR, {"size": 14, "wrap": True}, this_mac_only=this_mac_only)
    assert defaults.here(EDITOR, this_mac_only=this_mac_only) == {"theme": "dark", "size": 14, "wrap": True}


@pytest.mark.parametrize("sandboxed", [True, False])
@pytest.mark.parametrize("this_mac_only", [False, True])
def test_a_protected_domain_isnt_one_without_settings(defaults: Defaults, this_mac_only: bool, sandboxed: bool) -> None:
    assert read(defaults, EDITOR, this_mac_only=this_mac_only) == {}
    defaults.protect(EDITOR, this_mac_only=this_mac_only, sandboxed=sandboxed)
    with pytest.raises(Protected, match=r"^kitroll needs Full Disk Access to read it$"):
        read(defaults, EDITOR, this_mac_only=this_mac_only)
    with pytest.raises(Protected):
        write(defaults, EDITOR, {"size": 14}, this_mac_only=this_mac_only)
    assert not can_write(EDITOR, this_mac_only=this_mac_only)
    assert read(defaults, EDITOR, this_mac_only=not this_mac_only) == {}
    assert can_write(EDITOR, this_mac_only=not this_mac_only)


def test_what_macos_lets_only_be_read_isnt_changed(defaults: Defaults) -> None:
    defaults.set(EDITOR, {"size": 12})
    assert can_write(EDITOR)
    defaults.protect_from_changes(EDITOR)
    assert read(defaults, EDITOR) == {"size": 12} and not can_write(EDITOR)
    with pytest.raises(Protected, match=r"^kitroll needs Full Disk Access to change it$"):
        write(defaults, EDITOR, {"size": 14})


class Refused(Defaults):
    """macOS lets kitroll read everything, and defaults nothing: it shows no settings then, and no error."""

    def run(self, args: Sequence[str], *, input: bytes = b"", **_: object) -> Completed:
        if args[0] == "defaults":
            return Completed(0, to_xml({}), "")
        if input == b"damaged":
            raise KitrollError("plutil failed (exit 1)")
        return super().run(args, input=input)


@pytest.mark.parametrize("folder", ["Preferences", f"Containers/{EDITOR}/Data/Library/Preferences"])
def test_settings_that_only_the_file_shows_arent_taken_for_removed(folder: str, account: Path) -> None:
    file = account / "Library" / folder / f"{EDITOR}.plist"
    file.parent.mkdir(parents=True)
    file.write_bytes(plistlib.dumps({"size": 12}, fmt=plistlib.FMT_BINARY))
    with pytest.raises(Protected, match=r"^kitroll needs Full Disk Access to read it$"):
        read(Refused(account), EDITOR)
    assert read(Defaults(account), "com.example.viewer") == {}
    # A file without any is no reason to think so
    for nothing in (plistlib.dumps({}), b"damaged"):
        file.write_bytes(nothing)
        assert read(Refused(account), EDITOR) == {}


def test_files_for_another_mac_dont_count(account: Path) -> None:
    """A Mac that was set up from an older one can have that one's files too, by the identifier of its hardware."""
    Defaults(account).set(EDITOR, {"size": 12}, this_mac_only=True)
    assert read(Refused(account), EDITOR, this_mac_only=True) == {}


def test_a_write_that_fails_without_an_error_is_one(defaults: Defaults) -> None:
    defaults.set("com.example.broken", {"size": 14, "theme": "light"})
    with pytest.raises(KitrollError, match=r"what kitroll set in com\.example\.broken, .*: theme, wrap$"):
        write(defaults, "com.example.broken", {"size": 14, "theme": "dark", "wrap": True})


@pytest.mark.parametrize("year", ["0000", "31690739"])
def test_a_date_that_python_cant_hold_doesnt_keep_the_others_from_being_read(year: str) -> None:
    """plutil keeps such a date, and Python's own reader then refuses all of the property list."""
    xml = f"<date>{year}-12-30T00:00:00Z</date><date>2026-12-23T01:02:03Z</date>".encode()
    given: list[bytes] = []

    class Plutil(Defaults):
        def run(self, args: Sequence[str], *, input: bytes = b"", **_: object) -> Completed:
            if args[0] == "defaults":
                return Completed(0, xml, "")
            given.append(input)
            return Completed(0, plistlib.dumps({"size": 12}, fmt=plistlib.FMT_BINARY), "")

    assert read(Plutil(preferences.HOME), EDITOR) == {"size": 12}
    assert given == [b"<date>2001-01-01T00:00:00Z</date><date>2026-12-23T01:02:03Z</date>"]


def test_no_value_is_in_the_log_or_an_error(
    account: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, logged: Callable[[], str]
) -> None:
    old, new = "made-up-0ld-value", "made-up-n3w-value"
    (tmp_path / "old.plist").write_bytes(plistlib.dumps({"theme": old}))
    # With the runner that writes the log. There is nothing else on the PATH, so it can't find the real defaults
    for program, prints in {"defaults": f"/bin/cat '{tmp_path}/old.plist'", "plutil": "/bin/cat"}.items():
        (tmp_path / "bin").mkdir(exist_ok=True)
        (tmp_path / "bin" / program).write_text(f"#!/bin/sh\n{prints}\n", encoding="utf-8")
        (tmp_path / "bin" / program).chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))
    assert read(SubprocessRunner(), EDITOR) == {"theme": old}
    with pytest.raises(KitrollError, match="theme$") as error:
        write(SubprocessRunner(), EDITOR, {"theme": new})
    told = f"{error.value}{error.value.unlogged}{logged()}"
    assert f"ran defaults import {EDITOR} -: exit 0" in told
    assert old not in told and new not in told


@pytest.mark.parametrize("program", ["defaults", "killall"])
def test_no_test_reaches_the_real_programs(program: str) -> None:
    """Also not one that forgets the stand-in, or that starts kitroll as a program: see conftest.py."""
    with pytest.raises(KitrollError) as error:
        SubprocessRunner().run([program, "-help"])
    assert error.value.unlogged == f":\nno test may run {program}"
