import io
import logging
import os
from collections.abc import Callable, Iterator
from pathlib import Path

import apples
import pytest

from kitroll import apps, log, preferences
from kitroll.home import Home


@pytest.fixture(autouse=True)
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Home:
    """An empty home folder, with none of this Mac's own kitroll settings. For every test, so that none of them writes
    to the real one."""
    for name in os.environ:
        if name.startswith("KITROLL_"):
            monkeypatch.delenv(name)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(preferences, "HOME", tmp_path)
    return Home(tmp_path / ".kitroll")


@pytest.fixture(scope="session")
def refusing(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A folder with programs that only fail, in place of those that change settings, and quit or start apps. env can
    start one of the real ones, since it can take away the PATH."""
    folder = tmp_path_factory.mktemp("refusing")
    for name in ("defaults", "env", "killall", "open", "osascript"):
        (folder / name).write_text(f"#!/bin/sh\necho 'no test may run {name}' >&2\nexit 1\n", encoding="utf-8")
        (folder / name).chmod(0o755)
    return folder


@pytest.fixture(autouse=True)
def no_real_settings(refusing: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """For every test, and every program that one starts: the real ones work on the account and the screen of whoever
    runs the tests, whatever HOME says. A test that needs them has the stand-ins in defaults.py and desktop.py."""
    monkeypatch.setenv("PATH", f"{refusing}{os.pathsep}{os.environ['PATH']}")


@pytest.fixture(autouse=True)
def applications(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An empty folder in place of /Applications, so that no test depends on the apps of the Mac it runs on."""
    folder = tmp_path_factory.mktemp("Applications")
    monkeypatch.setattr(apps, "APPLICATIONS", folder)
    return folder


@pytest.fixture(autouse=True)
def apples_files(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> None:
    """Small versions of Apple's own files, so that no test depends on the macOS it runs on."""
    apples.install(tmp_path_factory.mktemp("Apple"), monkeypatch)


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
