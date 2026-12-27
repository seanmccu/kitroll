import io
import logging
import os
import subprocess
from collections.abc import Callable, Iterator
from pathlib import Path

import apples
import pytest

from kitroll import apps, full_disk_access, log, permissions, preferences, progress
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


@pytest.fixture(autouse=True)
def started_by_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    """So that no test depends on the app that it runs in, or on SSH."""
    monkeypatch.delenv(full_disk_access.STARTED_BY, raising=False)
    monkeypatch.delenv(full_disk_access.OVER_SSH, raising=False)


@pytest.fixture(autouse=True)
def no_progress(monkeypatch: pytest.MonkeyPatch) -> None:
    """So that no test depends on how fast the machine is: the line with the progress comes once a step takes a second,
    also into a screen that a test compares. A test of that line sets its own delay."""
    monkeypatch.setattr(progress, "DELAY_SECONDS", 3600)


@pytest.fixture(scope="session")
def refusing(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A folder with a defaults, a killall, an osascript, an open and an editor that only fail."""
    folder = tmp_path_factory.mktemp("refusing")
    for name in ("defaults", "killall", "osascript", "open", "editor"):
        # 127, as from a shell: another exit code of an editor doesn't count
        (folder / name).write_text(f"#!/bin/sh\necho 'no test may run {name}' >&2\nexit 127\n", encoding="utf-8")
        (folder / name).chmod(0o755)
    return folder


@pytest.fixture(autouse=True)
def no_real_settings(refusing: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """For every test, and every program that one starts: the real four work on the account and the screen of whoever
    runs the tests, whatever HOME says. A test that needs them has the stand-ins in defaults.py and desktop.py. And no
    test opens the editor of whoever runs it."""
    monkeypatch.setenv("PATH", f"{refusing}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("GIT_EDITOR", "editor")


@pytest.fixture(autouse=True)
def applications(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An empty folder in place of /Applications, so that no test depends on the apps of the Mac it runs on."""
    folder = tmp_path_factory.mktemp("Applications")
    monkeypatch.setattr(apps, "APPLICATIONS", folder)
    return folder


@pytest.fixture(autouse=True)
def no_record(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """So that no test reads what somebody allowed on the Mac it runs on. Without a file, it is as without Full Disk
    Access. A test that needs one has the stand-in in privacy.py."""
    monkeypatch.setattr(permissions, "RECORD", tmp_path / "no-record.db")


@pytest.fixture(autouse=True)
def apples_files(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> None:
    """Small versions of Apple's own files, so that no test depends on the macOS it runs on."""
    apples.install(tmp_path_factory.mktemp("Apple"), monkeypatch)


@pytest.fixture
def waits(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A file that is there once kitroll waits for a program, so that the program can tell when to send it a signal."""
    waits, wait = tmp_path / "waits", subprocess.Popen.wait

    def waiting(process: "subprocess.Popen[bytes]", timeout: float | None = None) -> int:
        waits.touch()
        return wait(process, timeout)

    monkeypatch.setattr(subprocess.Popen, "wait", waiting)
    return waits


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
