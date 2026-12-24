"""The TOML that kitroll writes: that it reads back as it was, and that a change in it reads well in git."""

import math
import tomllib
from datetime import date

import pytest

from kitroll.errors import KitrollError
from kitroll.toml_file import fits, quote_key, with_table, with_tables

type Tables = dict[str, dict[str, object]]

# A text and a key can be any of these
TEXTS = [
    "",
    "plain",
    "with space",
    "com.apple.dock",
    " # not a comment",
    "[table]",
    "a = 1",
    '"double"',
    "'single'",
    '"""',
    "'''",
    'C:\\new\\"',
    "\\\x7f",
    "one\ntwo\r\nthree\r",
    "\n[table]\n",
    "\u0085\u2028\u2029",
    "ключ",
    "👩‍💻",
    *map(chr, [*range(0x20), 0x7F]),
]


def dump(tables: Tables, notes: dict[str, dict[str, str]] | None = None) -> str:
    """The text of a new file."""
    return with_tables("", lambda name: True, tables, notes)


def test_the_form_is_sorted_with_one_item_on_a_line() -> None:
    tables: Tables = {
        "download": {"com.example.viewer": "Viewer"},
        "com.apple.dock": {
            "tilesize": 45,
            "persistent-apps": ["/System/Applications/Mail.app", "/Applications/Safari.app"],
            "autohide": True,
        },
    }
    notes = {"com.apple.dock": {"autohide": "hide the Dock automatically", "magnification": "not there"}, "gone": {}}
    text = """\
["com.apple.dock"]
autohide = true  # hide the Dock automatically
persistent-apps = ["/System/Applications/Mail.app", "/Applications/Safari.app"]
tilesize = 45

[download]
"com.example.viewer" = "Viewer"
"""
    assert dump(tables, notes) == text
    assert dump({}) == ""


@pytest.mark.parametrize("text", TEXTS)
def test_any_text_reads_back_as_it_was_in_every_place(text: str) -> None:
    tables: Tables = {text: {text: text, "list": [text, text]}, "other": {"key": "value"}}
    assert tomllib.loads(dump(tables)) == tables
    assert tomllib.loads(with_table(dump({"other": tables["other"]}), text, tables[text])) == tables


@pytest.mark.parametrize(
    "value",
    [
        0,
        -1,
        2**64,
        1.0,
        -0.0,
        0.1,
        1e16,
        1e-7,
        5e-324,
        math.inf,
        -math.inf,
        math.nan,
        True,
        False,
        [],
        [1, 1.5, "a", True],
    ],
)
def test_any_value_reads_back_as_it_was(value: object) -> None:
    back = tomllib.loads(dump({"table": {"key": value}}))["table"]["key"]
    # As text, since 1 == 1.0 == True, and nan isn't equal to itself
    assert repr(back) == repr(value)
    assert fits(value)


@pytest.mark.parametrize("value", [None, b"5ecret", date(2026, 12, 23), {"a": "5ecret"}, [["5ecret"]], "5ecret\udcff"])
def test_a_value_it_cant_write_is_an_error_that_names_the_item_and_not_the_value(value: object) -> None:
    with pytest.raises(KitrollError) as error:
        dump({"com.apple.dock": {"fine": 1, "tile size": value}})
    assert str(error.value).startswith("""can't write "tile size" in ["com.apple.dock"] as TOML: """)
    assert "5ecret" not in str(error.value)
    assert not fits(value)


@pytest.mark.parametrize("note", ["one\ntwo", "one\r\ntwo", "one\x00\x7ftwo"])
def test_a_comment_stays_on_its_line(note: str) -> None:
    assert dump({"table": {"key": 1}}, {"table": {"key": note}}) == "[table]\nkey = 1  # one two\n"


def test_replacing_a_table_leaves_the_others_as_they_were() -> None:
    before = '[a]\nkey = "[b]"  # a comment\n\n["b.c"]\nold = 1  # gone\n\n[d]\nlist = ["[b]"]\n'
    assert with_table(before, "b.c", {"new": 2}) == before.replace("old = 1  # gone", "new = 2")
    assert with_table(before, "c", {"new": 2}) == before.replace("[d]", "[c]\nnew = 2\n\n[d]")
    assert with_table(before, "b.c", {}) == before.replace('["b.c"]\nold = 1  # gone\n\n', "")
    assert with_table(before, "c", {}) == before


def test_replacing_some_tables_leaves_the_others_as_they_were() -> None:
    before = "[a1]\nkey = 1  # a comment\n\n[b1]\nold = 1\n\n[b2]\nold = 1\n\n[c1]\nkey = 1  # another\n"
    after = with_tables(before, lambda name: name.startswith("b"), {"b3": {"new": 1}, "b2": {"new": 2}, "b4": {}})
    assert after == "[a1]\nkey = 1  # a comment\n\n[b2]\nnew = 2\n\n[b3]\nnew = 1\n\n[c1]\nkey = 1  # another\n"


def test_replacing_a_table_in_a_file_without_any() -> None:
    assert with_table("", "a", {"key": 1}) == "[a]\nkey = 1\n"
    assert with_table("# About this file\n", "a", {"key": 1}) == "# About this file\n\n[a]\nkey = 1\n"
    assert with_table("[a]\nkey = 1\n", "a", {}) == ""


def test_only_a_key_that_needs_quotes_gets_them() -> None:
    assert [quote_key(key) for key in ("persistent-apps", "remote_login", "NSGlobalDomain", "3")] == [
        "persistent-apps",
        "remote_login",
        "NSGlobalDomain",
        "3",
    ]
    assert [quote_key(key) for key in ("com.apple.dock", "", "é")] == ['"com.apple.dock"', '""', '"é"']
