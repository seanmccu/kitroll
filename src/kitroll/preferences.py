"""macOS's own settings and those of its apps, which the program defaults reads and writes. They are in domains: one for
each app, by its identifier, and NSGlobalDomain for what all apps share.

defaults works on the account of whoever runs it, whatever HOME says. So no test may run the real one."""

import os
import plistlib
import pwd
import re
from collections.abc import Mapping
from contextlib import suppress
from pathlib import Path
from typing import Any

from kitroll.errors import KitrollError
from kitroll.runner import Runner

# The account's own home folder, which defaults uses. Path.home() goes by HOME, and that can name another one
HOME = Path(pwd.getpwuid(os.getuid()).pw_dir)
# A date that Python has no room for: before the year 1 or after 9999. Apps store the first one for "never"
NO_DATE = re.compile(rb"<date>(?!(?!0000)\d{4}-)[^<]*</date>")


class Protected(KitrollError):
    """macOS doesn't let kitroll read or change the settings of a domain. What to do about it is said once, for all of
    them (full_disk_access.py)."""


def read(runner: Runner, domain: str, *, this_mac_only: bool = False) -> dict[str, Any]:
    """All settings of a domain, by name. Empty if it has none. With this_mac_only, the ones that macOS keeps apart for
    this one Mac. Raises Protected if macOS doesn't let kitroll read them."""
    here: dict[str, Any] = {}
    protected = _is_protected(domain, this_mac_only, os.R_OK)
    if not protected:
        here = _parsed(runner, runner.run(_defaults("export", domain, this_mac_only)).stdout)
        # Not for one Mac's settings: a Mac can have files there of the one that it was set up from
        protected = not here and not this_mac_only and _has_settings(runner, domain)
    if protected:
        raise Protected("kitroll needs Full Disk Access to read it")
    return here


def write(runner: Runner, domain: str, settings: Mapping[str, object], *, this_mac_only: bool = False) -> None:
    """Set these settings of a domain. Its others stay as they are. Raises a KitrollError if one wasn't set, which is
    Protected if macOS doesn't let kitroll change them."""
    if not can_write(domain, this_mac_only=this_mac_only):
        raise Protected("kitroll needs Full Disk Access to change it")
    # As input, and not with defaults write, where each value would be on a command line that other programs can see
    data = plistlib.dumps(dict(settings), fmt=plistlib.FMT_BINARY)
    runner.run(_defaults("import", domain, this_mac_only), input=data)
    # It can fail without an error, such as when the file is locked
    here = read(runner, domain, this_mac_only=this_mac_only)
    if missing := [name for name, value in settings.items() if name not in here or here[name] != value]:
        raise KitrollError(f"macOS didn't keep what kitroll set in {domain}, and gave no reason: {', '.join(missing)}")


def can_write(domain: str, *, this_mac_only: bool = False) -> bool:
    """Whether macOS lets kitroll change the settings of a domain."""
    return not _is_protected(domain, this_mac_only, os.W_OK)


def to_xml(runner: Runner, settings: Mapping[str, object]) -> bytes:
    """A property list as text, sorted by its keys, for a file that git shows the changes of."""
    return _converted(runner, "xml1", plistlib.dumps(dict(settings), fmt=plistlib.FMT_BINARY))


def from_xml(runner: Runner, path: Path) -> dict[str, Any]:
    """The settings in a file that to_xml made."""
    try:
        settings = _parsed(runner, path.read_bytes())
    except KitrollError as e:
        raise KitrollError(f"{path} isn't a property list", unlogged=e.unlogged) from e
    if not isinstance(settings, dict):
        raise KitrollError(f"{path} must have a dictionary in it")
    return settings


def _parsed(runner: Runner, xml: bytes) -> dict[str, Any]:
    # A date is never a setting that somebody chose. Without this, one of them would keep all others from being read
    xml = NO_DATE.sub(b"<date>2001-01-01T00:00:00Z</date>", xml)
    settings: dict[str, Any] = plistlib.loads(_converted(runner, "binary1", xml))
    return settings


def _converted(runner: Runner, to: str, data: bytes) -> bytes:
    """A property list in another format. The XML can have control characters, such as the escape in a key of a Terminal
    profile. Python can't read or write those, and makes \\n of \\r\\n. plutil keeps them."""
    return runner.run(["plutil", "-convert", to, "-o", "-", "-"], input=data).stdout


def _defaults(what: str, domain: str, this_mac_only: bool) -> list[str]:
    return ["defaults", *(["-currentHost"] if this_mac_only else []), what, domain, "-"]


def _has_settings(runner: Runner, domain: str) -> bool:
    """Whether a file of the domain has settings in it. If macOS lets kitroll read it and not the program defaults, that
    shows none and no error, and a save would take them for removed."""
    for folder in _folders(domain):
        path = folder / f"{domain}.plist"
        with suppress(KitrollError):  # one that isn't a property list has none for macOS either
            if os.access(path, os.R_OK) and _parsed(runner, _converted(runner, "xml1", path.read_bytes())):
                return True
    return False


def _is_protected(domain: str, this_mac_only: bool, access: int) -> bool:
    """Whether the domain has a file that can't be read, or changed. defaults shows no settings then and no error, as if
    there were none. The settings for accessibility can be read but not changed."""
    # The name of a file for one Mac has the identifier of its hardware in it. The folder says enough
    name = "ByHost" if this_mac_only else f"{domain}.plist"
    # Not by opening it: macOS can ask on the screen before it lets one app open another's files
    paths = [folder / name for folder in _folders(domain)]
    return any(os.path.exists(path) and not os.access(path, access) for path in paths)


def _folders(domain: str) -> tuple[Path, Path]:
    """Where the file of a domain can be. The second one is the app's own folder. A sandboxed app has one, such as
    TextEdit."""
    return HOME / "Library/Preferences", HOME / "Library/Containers" / domain / "Data/Library/Preferences"
