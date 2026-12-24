"""One kitroll at a time: a lock on ~/.kitroll/lock. The system lets go of it when the process ends, however it ends, so
a crash never leaves it locked."""

import fcntl
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

RETRY_SECONDS = 0.2


@contextmanager
def hold(path: Path, waiting: Callable[[], None] = lambda: None) -> Iterator[None]:
    """Hold the lock. If another kitroll has it, call waiting once and wait until that one is done."""
    # kitroll's home folder, if this is the first command here. Only the user may look in it
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with path.open("ab") as file:  # never written to. Closing it lets go of the lock
        if not _try(file.fileno()):
            waiting()
            while not _try(file.fileno()):
                time.sleep(RETRY_SECONDS)
        yield


def _try(file: int) -> bool:
    try:
        fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return False
    return True
