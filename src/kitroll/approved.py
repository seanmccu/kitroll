"""The commands from kitroll.toml that may run on this Mac, ~/.kitroll/approved.json: the user was shown each of them
here, and approved it. kitroll.toml can come from another Mac or from GitHub, so what is in it isn't an answer.

The file has a hash of the commands for each item, and never their text. It is this Mac's own."""

import json
from collections.abc import Mapping
from hashlib import sha256
from pathlib import Path

from kitroll import files
from kitroll.parts import Commands

OPTION = "--approve-commands"  # of save, apply and restore, the only ones that can approve one


def new(path: Path, commands: Mapping[str, Commands]) -> dict[str, Commands]:
    """Those of the commands, by the name of their item, that may not run yet: they were never approved on this Mac, or
    one of an item's changed since."""
    approved = _read(path)
    return {name: each for name, each in commands.items() if approved.get(name) != _hash(each)}


def add(path: Path, commands: Mapping[str, Commands]) -> None:
    """Let these run from now on, in place of what the same items had before."""
    approved = _read(path) | {name: _hash(each) for name, each in commands.items()}
    files.replace(path, (json.dumps(approved, indent=2, sort_keys=True) + "\n").encode())


def _read(path: Path) -> dict[str, object]:
    """A file that isn't as kitroll wrote it approves nothing, so kitroll asks again."""
    try:
        approved = json.loads(path.read_bytes())
    except FileNotFoundError, ValueError:
        return {}
    return approved if isinstance(approved, dict) else {}


def _hash(commands: Commands) -> str:
    return sha256(json.dumps(list(commands)).encode()).hexdigest()
