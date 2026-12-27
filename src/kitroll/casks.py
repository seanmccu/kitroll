"""The Homebrew cask of an app: whether Homebrew installed it, or could have. The casks come from Homebrew's own copy on
the disk, so nothing here uses the network. The format of that file isn't documented, so one that looks different is an
error: if kitroll found no casks in it, it would take every app for one that has none."""

import json
import logging
import os
import plistlib
import re
from collections.abc import Collection, Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

from kitroll.errors import KitrollError
from kitroll.runner import Runner

APPLES_OWN = "com.apple."
# In Homebrew's cache. The * is the processor and the macOS version
DATA = "api/internal/packages.*.jws.json.payload"
# Any search for a cask makes Homebrew write the file if it is missing, out of date or damaged. brew update doesn't: it
# stops early when there is nothing new
FETCH = "brew search --cask brew"
# Where an app can keep settings that a person chose, of all that its cask removes. Not in a container: macOS names a
# sandboxed app's after the app, so no cask has to say where it is, and the others are of helpers or shared by apps
PLACE = re.compile(
    r"~/(\.(?!local/)"  # .local has programs and data
    # Not what macOS keeps there, nor crash reports, which some apps send with one of two libraries
    r"|Library/Application Support/"
    r"(?!com\.(apple|bugsnag|crashlytics)\b|bugsnag-|(CrashReporter|CloudDocs|FileProvider)/)"
    # The property lists are for the program defaults, and the app's own is read already. A * at the end stands for them
    r"|Library/Preferences/(?!.*(\.plist|\*$)))"
)
# What has no settings in there. The last one is what an app adds to browsers, in the folder of each
NO_PLACE = re.compile(r"[/.](caches?|logs?|NativeMessagingHosts)(/|\*?$)", re.IGNORECASE)

_log = logging.getLogger(__name__)


@dataclass(frozen=True)
class App:
    path: Path
    name: str  # without .app
    identifier: str | None  # None if its Info.plist is missing, can't be read or has none
    from_app_store: bool


@dataclass(frozen=True)
class Cask:
    token: str  # what brew install takes
    apps: frozenset[str]  # what its apps are called once they are installed, without .app
    removes: str = field(repr=False)  # its uninstall and zap steps as text, which has the identifiers of its apps

    @property
    def places(self) -> list[str]:
        """Where its apps may keep settings, as far as the steps tell. As Homebrew has them: with ~ for the home folder,
        and perhaps with a * for any text. Most aren't there on every Mac."""
        steps = [json.loads(text) for text in self.removes.split("\n") if text]
        return [path for path in _paths(steps) if PLACE.match(path) and not NO_PLACE.search(path)]


def apps_in(folder: Path) -> list[App]:
    """The apps in a folder and in the folders in it, without Apple's own."""
    apps = [_app(path) for path in _bundles(folder)]
    return [app for app in apps if not (app.identifier or "").startswith(APPLES_OWN)]


def app_store_apps_in(folder: Path) -> set[str]:
    """The names of the apps there that have a receipt of the App Store, also of Apple's own."""
    return {path.stem for path in _bundles(folder) if _has_receipt(path)}


def read_renames(runner: Runner) -> dict[str, str]:
    """What casks and formulae are called now, by their old names, both with the kind: cask docker is cask
    docker-desktop. Empty if Homebrew has no such data: a new Mac gets it with the first install."""
    try:
        data = _data(_file(runner))
        renames = {"brew": data["formula_renames"], "cask": data["cask_renames"]}
        return {f"{kind} {old}": f"{kind} {new}" for kind, names in renames.items() for old, new in names.items()}
    except (KitrollError, ValueError, KeyError, TypeError, AttributeError) as e:
        _log.debug(f"no new names of casks and formulae: {type(e).__name__}")
        return {}


def read_casks(runner: Runner) -> list[Cask]:
    """All of Homebrew's casks. Raises a KitrollError if its file isn't there, or isn't in the format known here."""
    path = _file(runner)
    try:
        data = _data(path)
        casks = [_cask(token, cask) for token, cask in data["casks"].items()]
        if not any(cask.apps for cask in casks) or not any(cask.removes for cask in casks):
            raise ValueError("no cask has an app, or none has steps to remove it")
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        raise KitrollError(
            f"Homebrew's list of casks isn't in the format that kitroll knows: {path}. If the file is damaged, "
            f"{FETCH} makes Homebrew write it again. If that doesn't help, kitroll needs an update"
        ) from e
    return casks


def read_tap_casks(runner: Runner, tokens: Sequence[str]) -> list[Cask]:
    """The casks with these tokens, such as you/tap/viewer. Homebrew's file has none from other people's taps."""
    if not tokens:
        return []
    info = ["brew", "info", "--json=v2", "--cask", *tokens]
    try:
        found = json.loads(runner.run(info, env={"HOMEBREW_NO_AUTO_UPDATE": "1"}).stdout)["casks"]
        return [_tap_cask(cask) for cask in found]
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        raise KitrollError("what brew info printed about casks isn't in the format that kitroll knows") from e


def find_cask(app: App, casks: Sequence[Cask], installed: Collection[str] = ()) -> str | None:
    """The token of the app's cask, or None if it has none. The identifier says more than the name, but can also be in
    the cask of another app. Of several that fit as well, it is the one that is installed."""
    by_name = {cask.token for cask in casks if app.name in cask.apps}
    by_identifier = {cask.token for cask in casks if app.identifier and _has(cask.removes, app.identifier)}
    found = by_name & by_identifier or by_identifier or by_name
    # The plain one before its variants, such as editor before editor@beta
    return min(found, key=lambda token: (token not in installed, "@" in token, token), default=None)


def _bundles(folder: Path) -> Iterator[Path]:
    # iterdir and not glob, which leaves out a folder that can't be read without an error
    for path in sorted(folder.iterdir()):
        if path.suffix == ".app":
            yield path
        elif path.is_dir():
            yield from sorted(inner for inner in path.iterdir() if inner.suffix == ".app")


def _app(path: Path) -> App:
    return App(path, path.stem, _identifier(path / "Contents/Info.plist"), _has_receipt(path))


def _identifier(plist: Path) -> str | None:
    try:
        identifier = plistlib.loads(plist.read_bytes())["CFBundleIdentifier"]
    except Exception as e:  # plistlib raises many kinds for a damaged file
        _log.debug(f"no identifier in {plist}: {type(e).__name__}")
        return None
    return identifier if isinstance(identifier, str) and identifier else None


def _has_receipt(app: Path) -> bool:
    # os.path.isdir, since Path.is_dir can raise an error for an app that can't be read
    return os.path.isdir(app / "Contents/_MASReceipt")


def _data(path: Path) -> Any:
    # The first line is a header, with a signature. The rest is the data
    return json.loads(path.read_bytes().partition(b"\n")[2])


def _file(runner: Runner) -> Path:
    """The file that Homebrew uses now. After an upgrade of macOS it starts a new one, and the old one can stay."""
    cache = Path(runner.run(["brew", "--cache"]).stdout.decode().strip())
    files = sorted(cache.glob(DATA), key=lambda path: path.stat().st_mtime)
    if not files:
        raise KitrollError(f"Homebrew has no list of its casks in {cache} yet. To make it fetch one, run {FETCH}")
    return files[-1]


def _cask(token: str, data: Any) -> Cask:
    apps, removes = set[str](), list[str]()
    for artifact in data.get("raw_artifacts", []):  # Homebrew leaves out what is empty
        match artifact:
            case [":app", [*_], {":target": target}]:
                apps.add(PurePosixPath(target).stem)
            case [":app", [*names], *_]:
                apps.update(PurePosixPath(name).stem for name in names)
            case [":app", *_]:
                raise ValueError("an app without a list of names")
            case [":uninstall" | ":zap", steps]:
                removes.append(json.dumps(steps, ensure_ascii=False))
    return Cask(token, frozenset(apps), "\n".join(removes))


def _tap_cask(data: Any) -> Cask:
    artifacts = data["artifacts"]
    apps = frozenset(PurePosixPath(artifact["target"]).stem for artifact in artifacts if "app" in artifact)
    removes = [artifact[key] for artifact in artifacts for key in ("uninstall", "zap") if key in artifact]
    return Cask(data["full_token"], apps, json.dumps(removes, ensure_ascii=False))


def _paths(steps: Any) -> Iterator[str]:
    """What the steps put in the Trash or delete. Not what they remove only if it is empty (rmdir): that is the folder
    of a developer, around those of the apps."""
    match steps:
        case str():
            yield steps
        case [*several]:
            for step in several:
                yield from _paths(step)
        case dict():
            for name, paths in steps.items():
                if name.removeprefix(":") in ("trash", "delete"):  # brew info has them without the :
                    yield from _paths(paths)


def _has(text: str, identifier: str) -> bool:
    """Whether the text has the whole identifier: com.example.app isn't in com.example.app-helper."""
    # The plain search first, since it is much faster
    return identifier in text and bool(re.search(rf"(?<![\w.-]){re.escape(identifier)}(?![\w-])", text))
