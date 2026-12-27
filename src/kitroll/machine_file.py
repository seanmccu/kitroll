"""kitroll.toml, the one file in a Mac's folder of the settings repo that the user edits: what to save of the Mac beyond
what kitroll finds, and what not to. docs/settings-repo.md has its keys."""

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from kitroll import toml_file
from kitroll.errors import SettingsError
from kitroll.saved_settings import IDENTIFIER, is_apples

LISTS = ("files", "skip", "steps")
APP_KEYS = ("download", "save", "restore")

# The text of a new one with nothing in it. Reading it gives an empty MachineFile
NEW_TEXT = """\
# What kitroll can't find out about this Mac by itself. You edit this file, and kitroll writes the others in its folder.
# Everything is optional. More about each key:
# https://github.com/seanmccu/kitroll/blob/main/docs/settings-repo.md

# Config files to keep, as paths in the home folder, such as ".zprofile". Never one with a secret in it
files = []

# What is never saved or restored, by the name that kitroll status shows, such as "cask docker-desktop"
skip = []

# Your own steps, at the end of the checklist, such as "Clone your repos"
steps = []

# An app that needs help gets a table of its own, by its identifier. Copy these lines to the end of the file, without
# the #, and keep what the app needs: download if Homebrew doesn't have it, save and restore if it exports its settings
# itself.
# [app."com.example.viewer"]
# download = "https://example.com/download"
# save = '''viewer --export "$KITROLL_FILE"'''
# restore = '''viewer --import "$KITROLL_FILE"'''
"""


def new_text(skip: Sequence[str]) -> str:
    """The text of a new one that has these names under skip."""
    if not skip:
        return NEW_TEXT
    listed = "".join(f"    {toml_file.quote(name)},\n" for name in skip)
    return NEW_TEXT.replace("\nskip = []\n", f"\nskip = [\n{listed}]\n")


@dataclass(frozen=True)
class App:
    """How to help one app. It has both commands or none."""

    download: str | None = None  # the page to get it from
    save: str | None = None  # the command that writes its settings to $KITROLL_FILE
    restore: str | None = None  # the command that reads them from there


@dataclass(frozen=True)
class MachineFile:
    files: tuple[str, ...] = ()  # config files to keep, as they are in the file: nothing has checked the paths
    skip: tuple[str, ...] = ()  # names of items that are never saved or restored
    steps: tuple[str, ...] = ()  # the user's own steps for the checklist
    apps: Mapping[str, App] = field(default_factory=dict)  # by the app's identifier

    @property
    def left_out(self) -> tuple[str, ...]:
        """What is under skip, and what counts as if it were: the settings that kitroll saved by itself of an app that
        has commands now."""
        return (*self.skip, *(f"setting {identifier}" for identifier, app in self.apps.items() if app.save))


def read(path: Path) -> MachineFile:
    """The file, checked. A SettingsError has every problem in it, and never a value: that can be a command."""
    table = toml_file.read(path)
    if table is None:
        raise SettingsError([f"{path} doesn't exist"])
    if problems := [f"{path}: {problem}" for problem in _problems(table)]:
        raise SettingsError(problems)
    return MachineFile(
        files=tuple(table.get("files", ())),
        skip=tuple(table.get("skip", ())),
        steps=tuple(table.get("steps", ())),
        # Empty text counts as not there, as in kitroll's settings
        apps={
            name: App(**{key: text for key, text in app.items() if text}) for name, app in table.get("app", {}).items()
        },
    )


def _problems(table: Mapping[str, Any]) -> Iterator[str]:
    for key, value in table.items():
        if key == "app":
            yield from _app_problems(value)
        elif key not in LISTS:
            yield f"{toml_file.quote_key(key)} isn't a key kitroll knows"
        elif not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            yield f'{key} must be a list of texts, such as ["one", "two"]'


def _app_problems(apps: Any) -> Iterator[str]:
    example = '[app."com.example.viewer"], with the app\'s identifier in quotes'
    if not isinstance(apps, dict):
        yield f"app must be a table for each app: {example}"
        return
    for identifier, app in apps.items():
        name = f"app.{toml_file.quote_key(identifier)}"
        if not isinstance(app, dict):
            yield f"{name} isn't a table for an app: {example}"
            continue
        for key, value in app.items():
            if key not in APP_KEYS:
                # Without the quotes, each part of the identifier is a table in the one before it
                hint = f". A table for an app is {example}" if isinstance(value, dict) else ""
                yield f"{name}.{toml_file.quote_key(key)} isn't a key kitroll knows{hint}"
            elif not isinstance(value, str):
                yield f"{name}.{key} must be text, in quotes"
        # What an app exports gets a folder with this name in the settings repo
        if app.get("save") and (is_apples(identifier) or not IDENTIFIER.fullmatch(identifier)):
            yield f"{name} can't have save and restore: they are only for the identifier of an app that isn't Apple's"
        for one, other in (("save", "restore"), ("restore", "save")):
            if app.get(one) and not app.get(other):
                yield f"{name} has {one} without {other}: add {other}, or take {one} out"
