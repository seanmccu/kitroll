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
from kitroll.errors import SettingsError
from kitroll.home import Home

PREFIX = "KITROLL_"
# These aren't settings: they say where the settings are, and whether to show the log as it happens
CONFIG = f"{PREFIX}CONFIG"
DEBUG = f"{PREFIX}DEBUG"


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
    table = _read(path)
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
        where = env_name(url.key) if url.source is Source.ENVIRONMENT else f"{path}: {url.key}"
        problems.append(f"{where} has a user name, password or token in it: take it out, and let git sign in itself")
    if problems:
        raise SettingsError(problems)
    return Settings(
        file=None if table is None else path,
        all=tuple(found.values()),
        repo_url=url.value,
        machine_name=found["machine.name"].value,
    )


def has_credentials(url: str) -> bool:
    """Whether the URL carries a secret, or could: an HTTPS user name can be a token. An SSH one can't."""
    scheme, separator, rest = url.partition("://")
    if not separator:
        return False
    user, at, _ = re.split(r"[/?#]", rest, maxsplit=1)[0].rpartition("@")
    return bool(at) and (":" in user or scheme.lower() != "ssh")


def _read(path: Path) -> dict[str, Any] | None:
    """The settings file's contents, or None if there is no such file."""
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except OSError as e:
        raise SettingsError([f"can't read {path}: {e.strerror or e}"]) from e
    except UnicodeDecodeError as e:
        raise SettingsError([f"{path} isn't UTF-8 text: save it as UTF-8"]) from e
    except tomllib.TOMLDecodeError as e:
        raise SettingsError([f"{path} isn't valid TOML: {e}"]) from e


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
