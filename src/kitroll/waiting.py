"""The waiting list, ~/.kitroll/waiting.json: what the folder in the settings repo has and this Mac never got, each with
why. A save leaves those in the folder.

It belongs to one clone of the settings repo. A Mac that is set up again starts without the old list."""

import json
from collections.abc import Mapping
from pathlib import Path

from kitroll import files
from kitroll.errors import KitrollError


def read(path: Path) -> dict[str, str] | None:
    """Why each item waits, by name. None if there is no list: this Mac never finished a save or a restore, so
    everything in its folder waits."""
    try:
        names = json.loads(path.read_bytes())
    except FileNotFoundError:
        return None
    except ValueError:
        names = None
    if not isinstance(names, dict) or not all(isinstance(why, str) for why in names.values()):
        raise KitrollError(
            f"{path} isn't as kitroll wrote it. Delete it: what differs from this Mac's folder then waits for a restore"
        )
    return names


def write(path: Path, names: Mapping[str, str] | None) -> None:
    """None removes the list, so that everything in the folder waits."""
    if names is None:
        path.unlink(missing_ok=True)
    else:
        files.replace(path, (json.dumps(names, indent=2, sort_keys=True) + "\n").encode())
