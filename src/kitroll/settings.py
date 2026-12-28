"""kitroll's settings, read in three layers. A later one wins:

1. the defaults that ship in the package (defaults.toml), which also list every setting;
2. this Mac's settings file: ~/.kitroll/config.toml, or the one that --config or KITROLL_CONFIG names;
3. environment variables: KITROLL_<TABLE>_<KEY>.
"""

import re
import tomllib
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from enum import StrEnum
from importlib import resources
from pathlib import Path
from typing import Any

from kitroll import home as home_folder
from kitroll import toml_file
from kitroll.errors import SettingsError
from kitroll.home import Home
from kitroll.log import UNESCAPED

PREFIX = "KITROLL_"
# These aren't settings: they say where the settings are, and whether to show the log as it happens
CONFIG = f"{PREFIX}CONFIG"
DEBUG = f"{PREFIX}DEBUG"

# How a settings file starts that kitroll makes
NEW_TEXT = "# kitroll's settings on this Mac. They are never synced: kitroll config shows them.\n"


class Source(StrEnum):
    """Which layer a setting's value came from."""

    DEFAULT = "default"
    FILE = "file"
    ENVIRONMENT = "environment"


@dataclass(frozen=True)
class Setting:
    key: str
    value: str | None
    source: Source


@dataclass(frozen=True)
class Settings:
    file: Path | None  # the settings file that was read, if there is one
    all: tuple[Setting, ...]
    repo_url: str | None
    machine_name: str | None


def env_name(key: str) -> str:
    """The environment variable for a setting: KITROLL_REPO_URL for repo.url."""
    return PREFIX + key.replace(".", "_").upper()


def debug_wanted(environ: Mapping[str, str]) -> bool:
    """Whether DEBUG is on: set to anything but 0."""
    return environ.get(DEBUG, "") not in ("", "0")


def load(home: Home, environ: Mapping[str, str], config: Path | None = None) -> Settings:
    """The settings, checked. config names a settings file to read instead of the home folder's. It has to exist, so
    that a typo in its name doesn't quietly leave every setting at its default."""
    known = _flatten(tomllib.loads(resources.files("kitroll").joinpath("defaults.toml").read_text(encoding="utf-8")))
    named = config or (Path(environ[CONFIG]) if environ.get(CONFIG) else None)
    path = (named or home.config).absolute()
    table = toml_file.read(path)
    if table is None and named is not None:
        raise SettingsError([f"{path} doesn't exist"])
    in_file = _flatten(table or {}, stop_at=known)

    problems = [f"{path}: {key} isn't a setting kitroll knows" for key in in_file if key not in known]
    variables = {home_folder.VARIABLE, CONFIG, DEBUG, *map(env_name, known)}
    problems += [
        f"the environment variable {name} isn't one kitroll knows"
        for name in sorted(environ)
        if name.startswith(PREFIX) and name not in variables
    ]
    found = {}
    for key, default in known.items():
        value, source = default, Source.DEFAULT
        if key in in_file:
            value, source = in_file[key], Source.FILE
            if not isinstance(value, str):
                problems.append(f"{path}: {key} must be text, in quotes")
        if environ.get(env_name(key)):
            value, source = environ[env_name(key)], Source.ENVIRONMENT
        found[key] = Setting(key, value or None, source)

    url = found["repo.url"]
    if isinstance(url.value, str) and has_credentials(url.value):
        problems.append(
            f"{_where(url, path)} has a user name, password or token in it: take it out, and let git sign in itself"
        )
    if problems:
        raise SettingsError(problems)
    return Settings(
        file=None if table is None else path,
        all=tuple(found.values()),
        repo_url=url.value,
        machine_name=found["machine.name"].value,
    )


def with_values(settings: Settings, values: Mapping[str, str]) -> str | None:
    """The text of the settings file with these values in it, for a Mac that is being set up. None if it has them
    already."""
    found = {setting.key: setting for setting in settings.all}
    if problems := [
        f"{_where(found[key], settings.file)} is set, to something else than this command says. Take one of them out"
        for key, value in values.items()
        if found[key].value not in (None, value)
    ]:
        raise SettingsError(problems)
    missing = [key for key, value in values.items() if (found[key].value, found[key].source) != (value, Source.FILE)]
    if not missing:
        return None
    text = settings.file.read_text(encoding="utf-8") if settings.file else NEW_TEXT
    for key in missing:
        table, _, name = key.partition(".")
        text = toml_file.with_table(text, table, {name: values[key]})  # each table has one setting
    return text


def _where(setting: Setting, file: Path | None) -> str:
    """The place that a setting's value came from."""
    return env_name(setting.key) if setting.source is Source.ENVIRONMENT else f"{file}: {setting.key}"


def has_credentials(url: str) -> bool:
    """Whether the URL carries a secret, or could: an HTTPS user name can be a token. An SSH one can't."""
    scheme, separator, rest = url.partition("://")
    if not separator:
        return False
    user, at, _ = re.split(r"[/?#]", rest, maxsplit=1)[0].rpartition("@")
    if at:
        return ":" in user or scheme.lower() != "ssh"
    return re.match(UNESCAPED, rest) is not None


def _flatten(table: Mapping[str, Any], stop_at: Collection[str] = (), parent: str = "") -> dict[str, Any]:
    """{"repo.url": ...} from {"repo": {"url": ...}}. A key in stop_at is kept whole, even if it holds a table."""
    flat: dict[str, Any] = {}
    for name, value in table.items():
        key = f"{parent}{name}"
        if isinstance(value, dict) and key not in stop_at:
            flat.update(_flatten(value, stop_at, f"{key}."))
        else:
            flat[key] = value
    return flat
