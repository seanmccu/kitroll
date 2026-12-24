import io
import logging
import os
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from kitroll import apps, log
from kitroll.home import Home


@pytest.fixture(autouse=True)
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Home:
    """An empty home folder, with none of this Mac's own kitroll settings. For every test, so that none of them writes
    to the real one."""
    for name in os.environ:
        if name.startswith("KITROLL_"):
            monkeypatch.delenv(name)
    monkeypatch.setenv("HOME", str(tmp_path))
    return Home(tmp_path / ".kitroll")


@pytest.fixture(autouse=True)
def applications(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An empty folder in place of /Applications, so that no test depends on the apps of the Mac it runs on."""
    folder = tmp_path_factory.mktemp("Applications")
    monkeypatch.setattr(apps, "APPLICATIONS", folder)
    return folder


@pytest.fixture
def logged() -> Iterator[Callable[[], str]]:
    """What kitroll has logged so far in this test, as its log has it."""
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(log.Formatter())
    log.LOGGER.addHandler(handler)
    log.LOGGER.setLevel(logging.DEBUG)
    yield stream.getvalue
    log.LOGGER.removeHandler(handler)
    log.LOGGER.setLevel(logging.NOTSET)
