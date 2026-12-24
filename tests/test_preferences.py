"""Reading and writing macOS's settings, with a fake defaults that has them in a throwaway home folder."""

import plistlib
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

import pytest
from defaults import Defaults

from kitroll import preferences
from kitroll.errors import KitrollError
from kitroll.preferences import Protected, read, write
from kitroll.runner import SubprocessRunner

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
    with pytest.raises(Protected, match=f"^macOS doesn't let kitroll read the settings of {EDITOR}. .* Full Disk Acc"):
        read(defaults, EDITOR, this_mac_only=this_mac_only)
    with pytest.raises(Protected):
        write(defaults, EDITOR, {"size": 14}, this_mac_only=this_mac_only)
    assert read(defaults, EDITOR, this_mac_only=not this_mac_only) == {}


def test_what_macos_lets_only_be_read_isnt_changed(defaults: Defaults) -> None:
    defaults.set(EDITOR, {"size": 12})
    defaults.protect_from_changes(EDITOR)
    assert read(defaults, EDITOR) == {"size": 12}
    with pytest.raises(Protected, match=f"^macOS doesn't let kitroll change the settings of {EDITOR}. .* Full Disk Ac"):
        write(defaults, EDITOR, {"size": 14})


def test_a_write_that_fails_without_an_error_is_one(defaults: Defaults) -> None:
    defaults.set("com.example.broken", {"size": 14, "theme": "light"})
    with pytest.raises(KitrollError, match=r"what kitroll set in com\.example\.broken, .*: theme, wrap$"):
        write(defaults, "com.example.broken", {"size": 14, "theme": "dark", "wrap": True})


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
