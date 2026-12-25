"""Writing a file so that a crash leaves the old version or the new one, never half of one, and a place for a file that
is soon gone."""

import os
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


def replace(path: Path, content: bytes, mode: int = 0o600) -> None:
    """Write content to path, creating its folder if needed. mode is the file's from then on."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(prefix=".kitroll-", suffix=".tmp", dir=path.parent)
    temporary = Path(name)
    try:
        with os.fdopen(handle, "wb") as f:
            f.write(content)
            os.fchmod(f.fileno(), mode)
            f.flush()
            os.fsync(f.fileno())
        temporary.replace(path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def replace_or_remove(path: Path, text: str) -> None:
    """Write text to path, or remove the file if there is no text. For the files in the settings repo that kitroll
    writes: one with nothing left in it goes."""
    if text:
        replace(path, text.encode(), 0o644)
    else:
        path.unlink(missing_ok=True)


@contextmanager
def throwaway(name: str) -> Iterator[Path]:
    """A path for a file with this name, in a folder that only the user can read, and that is gone afterwards with all
    that is in it."""
    with tempfile.TemporaryDirectory(prefix="kitroll-", ignore_cleanup_errors=True) as folder:
        yield Path(folder) / name
