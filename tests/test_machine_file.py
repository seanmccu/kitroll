"""kitroll.toml: what is read from it, and what is refused."""

from pathlib import Path

import pytest

from kitroll.errors import SettingsError
from kitroll.machine_file import APP_KEYS, LISTS, NEW_TEXT, App, MachineFile, new_text, read


@pytest.fixture
def path(tmp_path: Path) -> Path:
    return tmp_path / "kitroll.toml"


def problems(path: Path, text: str) -> list[str]:
    """What is wrong with a file that has this text, without the path that each problem starts with."""
    path.write_text(text, encoding="utf-8")
    with pytest.raises(SettingsError) as error:
        read(path)
    assert all(problem.startswith(f"{path}: ") for problem in error.value.problems)
    return [problem.removeprefix(f"{path}: ") for problem in error.value.problems]


def test_every_key_is_read_in_the_order_of_the_file(path: Path) -> None:
    path.write_text(
        """
files = [".zprofile", ".gitconfig"]
skip = ["setting com.apple.dock tilesize", "cask docker-desktop"]
steps = ["Enter the license", "Clone your repos"]

[app."com.example.viewer"]
download = "https://example.com/download"

[app."com.example.editor"]
save = '''editor --export "$KITROLL_FILE"'''
restore = '''editor --import "$KITROLL_FILE"'''

[app."com.example.empty"]
download = ""
""",
        encoding="utf-8",
    )
    assert read(path) == MachineFile(
        files=(".zprofile", ".gitconfig"),
        skip=("setting com.apple.dock tilesize", "cask docker-desktop"),
        steps=("Enter the license", "Clone your repos"),
        apps={
            "com.example.viewer": App(download="https://example.com/download"),
            "com.example.editor": App(
                save='editor --export "$KITROLL_FILE"', restore='editor --import "$KITROLL_FILE"'
            ),
            "com.example.empty": App(),
        },
    )


def test_the_settings_of_an_app_that_has_commands_are_left_out_as_if_under_skip() -> None:
    apps = {"com.example.viewer": App(download="x"), "com.example.editor": App(save="x", restore="x")}
    assert MachineFile(skip=("cask viewer",), apps=apps).left_out == ("cask viewer", "setting com.example.editor")


def test_a_new_file_is_empty(path: Path) -> None:
    path.write_text(NEW_TEXT, encoding="utf-8")
    assert read(path) == MachineFile()


def test_a_new_file_can_have_names_under_skip(path: Path) -> None:
    names = ["cask viewer", 'setting com.example.viewer "a\\b"']
    path.write_text(new_text(names), encoding="utf-8")
    assert read(path) == MachineFile(skip=tuple(names))
    assert new_text(["cask viewer"]) == NEW_TEXT.replace("skip = []", 'skip = [\n    "cask viewer",\n]')
    assert new_text([]) == NEW_TEXT


def test_a_new_file_has_every_key_and_its_example_works(path: Path) -> None:
    text, start, example = NEW_TEXT.partition("# [app.")
    path.write_text(text + (start + example).replace("# ", ""), encoding="utf-8")
    (app,) = read(path).apps.values()
    assert all(getattr(app, key) for key in APP_KEYS)
    assert all(f"\n{key} = []\n" in text for key in LISTS)


def test_every_key_it_doesnt_know_is_named(path: Path) -> None:
    text = 'file = []\n"a.b\\n" = 1\n[app."com.example.viewer"]\nsav = "5ecret"\n[other]\nkey = 1\n'
    assert problems(path, text) == [
        "file isn't a key kitroll knows",
        '"a.b\\n" isn\'t a key kitroll knows',
        'app."com.example.viewer".sav isn\'t a key kitroll knows',
        "other isn't a key kitroll knows",
    ]


def test_every_value_of_the_wrong_type_is_named_and_not_shown(path: Path) -> None:
    text = 'files = "5ecret"\nskip = ["5ecret", 1]\nsteps = { a = "5ecret" }\n[app.viewer]\ndownload = ["5ecret"]\n'
    assert problems(path, text) == [
        'files must be a list of texts, such as ["one", "two"]',
        'skip must be a list of texts, such as ["one", "two"]',
        'steps must be a list of texts, such as ["one", "two"]',
        "app.viewer.download must be text, in quotes",
    ]


@pytest.mark.parametrize(
    ("text", "start"),
    [
        ('app = "5ecret"', "app must be a table for each app"),
        ('[app]\nsave = "5ecret"', "app.save isn't a table for an app"),
        (
            '[app.com.example.viewer]\nsave = "5ecret"',
            "app.com.example isn't a key kitroll knows. A table for an app is",
        ),
    ],
)
def test_an_app_that_isnt_a_table_of_its_own_gets_an_example(path: Path, text: str, start: str) -> None:
    (problem,) = problems(path, text)
    assert problem.startswith(start)
    assert '[app."com.example.viewer"], with the app\'s identifier in quotes' in problem
    assert "5ecret" not in problem


@pytest.mark.parametrize(("one", "other"), [("save", "restore"), ("restore", "save")])
def test_save_and_restore_need_each_other(path: Path, one: str, other: str) -> None:
    problem = [f"app.viewer has {one} without {other}: add {other}, or take {one} out"]
    assert problems(path, f'[app.viewer]\n{one} = "5ecret"\n') == problem
    assert problems(path, f'[app.viewer]\n{one} = "5ecret"\n{other} = ""\n') == problem


@pytest.mark.parametrize("identifier", ["../../viewer", "-viewer", "a b", "", "com.apple.dock", "a\\u001bb"])
def test_only_an_app_that_isnt_apples_can_have_commands_and_its_identifier_has_to_be_one(
    path: Path, identifier: str
) -> None:
    """It becomes the name of a folder."""
    (problem,) = problems(path, f'[app."{identifier}"]\nsave = "5ecret"\nrestore = "5ecret"\n')
    assert problem.endswith(
        "can't have save and restore: they are only for the identifier of an app that isn't Apple's"
    )
    assert "5ecret" not in problem and "\x1b" not in problem
    path.write_text(f'[app."{identifier}"]\ndownload = "https://example.com"\n', encoding="utf-8")
    assert len(read(path).apps) == 1


def test_a_file_that_isnt_there_is_an_error(path: Path) -> None:
    with pytest.raises(SettingsError) as error:
        read(path)
    assert error.value.problems == (f"{path} doesn't exist",)
