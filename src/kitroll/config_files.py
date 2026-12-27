"""Config files, the part of a Mac's setup that is copied as it is: the ones under files in kitroll.toml. In a Mac's
folder they are in files/, laid out as in the home folder."""

import os
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from fnmatch import fnmatchcase
from pathlib import Path, PurePosixPath

from kitroll import files, toml_file
from kitroll.errors import KitrollError, SettingsError
from kitroll.parts import Commands, Item, Result, Step

FOLDER = "files"
FINDERS_OWN = ".DS_Store"  # Finder leaves one in every folder that somebody opens

# Names that kitroll never takes, with why. A * stands for any text, also with a / in it, and upper and lower case are
# the same, as they are on a Mac's disk: here they are lower case
SECRET = "it may hold a secret"
MEMLOFT = "memloft syncs it, and two tools can't both write one file"
REFUSED = {
    SECRET: (
        ".ssh/*",
        ".gnupg/*",
        ".aws/*",
        ".azure/*",
        ".kube/*",
        ".docker/config.json",
        ".netrc",
        ".npmrc",
        ".pypirc",
        ".pgpass",
        ".my*.cnf",
        ".curlrc",
        ".wgetrc",
        ".terraformrc",
        ".m2/settings*.xml",
        ".gradle/gradle.properties",
        ".git-credentials",
        ".config/gh/hosts.yml",
        "*glab-cli/config.yml",
        "*rclone.conf",
        ".config/gcloud/*",
        ".config/1password/*",
        ".config/op/*",
        "library/keychains/*",
        "library/cookies/*",
        "*sh_history",
        "*.history",
        ".histfile",
        ".zhistory",
        ".claude.json*",
        ".parsec/user.bin",
        "*.pem",
        "*.key",
        "*.p12",
        "*.pfx",
        "*id_rsa*",
        "*id_ed25519*",
        "*id_ecdsa*",
        "*.env",
        "*.env.*",
        "*.envrc",
        "*secret*",
        "*token*",
        "*credential*",
        "*password*",
    ),
    MEMLOFT: (
        ".claude/claude*.md",
        ".claude/projects/*/memory/*",
        ".claude/skills/*/skill*.md",
        ".claude/rules/*",
    ),
    "it is kitroll's own, and each Mac has its own": (".kitroll/*",),
}

# Config files that many people keep. status names those that are here and not listed
WELL_KNOWN = (
    ".zshrc",
    ".zprofile",
    ".zshenv",
    ".bashrc",
    ".bash_profile",
    ".profile",
    ".inputrc",
    ".editorconfig",
    ".gitconfig",
    ".gitignore_global",
    ".config/git/config",
    ".config/git/ignore",
    ".vimrc",
    ".config/nvim/init.lua",
    ".config/nvim/init.vim",
    ".tmux.conf",
    ".config/tmux/tmux.conf",
    ".config/starship.toml",
    ".config/fish/config.fish",
    ".config/ghostty/config",
    ".wezterm.lua",
    ".config/alacritty/alacritty.toml",
    ".config/kitty/kitty.conf",
    ".config/zed/settings.json",
    ".config/zed/keymap.json",
    ".config/karabiner/karabiner.json",
    ".hammerspoon/init.lua",
    ".aerospace.toml",
    ".config/aerospace/aerospace.toml",
    ".config/mise/config.toml",
    ".tool-versions",
    ".claude/settings.json",
    "Library/Application Support/Code/User/settings.json",
    "Library/Application Support/Code/User/keybindings.json",
)


@dataclass(frozen=True)
class Content:
    """What is saved of a file. Git keeps no other permission than whether it can be run."""

    data: bytes = field(repr=False)
    executable: bool = False


class ConfigFiles:
    noun = "config file"

    def __init__(self, home: Path, names: Sequence[str]) -> None:
        """names are the files to keep, as paths in the home folder. Raises SettingsError if one can't be."""
        problems = [f"files in kitroll.toml: {name}: {why}" for name in names if (why := _problem(home, name))]
        if problems:
            raise SettingsError(problems)
        self._home = home
        self._names = tuple(dict.fromkeys(names))

    def commands(self) -> Mapping[str, Commands]:
        return {}

    def read(self) -> list[Item]:
        items = []
        for name in self._names:
            try:
                items.append(_item(name, self._home / name))
            except FileNotFoundError, NotADirectoryError:
                continue  # it isn't there. Any other error means that it is, and can't be read
        return items

    def to_close(self, items: Sequence[Item]) -> Sequence[str]:
        return ()

    def restore(self, items: Sequence[Item]) -> Iterator[Result]:
        for item in items:
            try:
                _write(self._home / _name(item), _content(item))
            except OSError as e:
                yield Result(item.name, KitrollError(f"it can't be written: {e.strerror or e}"))
            else:
                yield Result(item.name)

    def replaced(self, items: Sequence[Item]) -> list[Item]:
        return [_item(name, path) for item in items if (path := self._home / (name := _name(item))).exists()]

    def to_do(self, waits: Sequence[tuple[Item, str]]) -> Mapping[str, Step]:
        return {}

    def load(self, folder: Path) -> list[Item]:
        root = folder / FOLDER
        items = []
        for path in sorted(root.rglob("*")):
            if path.name == FINDERS_OWN or (path.is_dir() and not path.is_symlink()):
                continue
            name = path.relative_to(root).as_posix()
            why = "it is a link" if path.is_symlink() else _refused(name)
            if why:
                raise KitrollError(f"{path}: kitroll doesn't take this file: {why}. Remove it from the settings repo")
            item = _item(name, path)
            if first := self.needs_first(item):  # read doesn't look at it, so a restore would replace it unseen
                about = "to keep it. Otherwise the next save takes it out of the settings repo"
                item = replace(item, step=Step(f"{first} in kitroll.toml", about))
            items.append(item)
        return items

    def store(self, folder: Path, items: Sequence[Item]) -> None:
        root = folder / FOLDER
        keep = {root / _name(item) for item in items}
        # What goes comes first: a file can be where a folder was
        for parent, _, names in os.walk(root, topdown=False):
            for path in (Path(parent, name) for name in names):
                if path not in keep:
                    path.unlink()
            if not any(Path(parent).iterdir()):
                Path(parent).rmdir()
        for item in items:
            content = _content(item)
            files.replace(root / _name(item), content.data, 0o755 if content.executable else 0o644)

    def gaps(self) -> dict[str, str]:
        missing = [name for name in self._names if not (self._home / name).exists()]
        unlisted = [name for name in WELL_KNOWN if name not in self._names and (self._home / name).is_file()]
        return {_item_name(name): "it is under files in kitroll.toml, and isn't on this Mac" for name in missing} | {
            _item_name(name): "to keep it, add it to files in kitroll.toml" for name in unlisted
        }

    def protected(self, items: Sequence[Item]) -> Sequence[str]:
        return ()

    def why_unsure(self, item: Item) -> None:
        return None  # a file is there or it isn't

    def needs_first(self, item: Item) -> str | None:
        name = _name(item)
        return None if name in self._names else f"add {toml_file.quote(name)} to files"


def _problem(home: Path, name: str) -> str | None:
    """Why a file that was listed can't be kept."""
    path = PurePosixPath(name)
    if not name or path.is_absolute() or name.startswith("~") or ".." in path.parts or str(path) != name:
        return "write it as a path in the home folder, such as .zprofile or .config/git/config"
    if (home / name).is_dir():
        return "it is a folder. List the files in it that you want to keep"
    if why := _refused(name):
        return why
    home, real = home.resolve(), (home / name).resolve()
    where = real.relative_to(home).as_posix() if real.is_relative_to(home) else real.name
    return f"it leads to {where}: {why}" if (why := _refused(where)) else None


def _refused(name: str) -> str | None:
    """Why kitroll never takes a file with this name."""
    for why, patterns in REFUSED.items():
        if any(fnmatchcase(name.casefold(), pattern) for pattern in patterns):
            return why
    return None


def _item_name(name: str) -> str:
    return f"file {name}"


def _name(item: Item) -> str:
    return item.name.removeprefix("file ")


def _item(name: str, path: Path) -> Item:
    return Item(_item_name(name), Content(path.read_bytes(), os.access(path, os.X_OK)))


def _content(item: Item) -> Content:
    assert isinstance(item.value, Content)
    return item.value


def _write(path: Path, content: Content) -> None:
    """Write a config file. One that is a link stays one, and one that is there keeps who may read it."""
    path = path.resolve()
    mode = path.stat().st_mode & 0o777 if path.exists() else 0o644
    # Whoever may read it may run it, or nobody
    files.replace(path, content.data, mode | (mode & 0o444) >> 2 if content.executable else mode & ~0o111)
