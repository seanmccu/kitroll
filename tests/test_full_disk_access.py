"""What kitroll says about Full Disk Access: which app needs it, how to turn it on, and what that allows."""

from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest
from bundles import install
from desktop import Desktop

from kitroll.full_disk_access import OVER_SSH, STARTED_BY, how_to_turn_on, steps, what_it_allows
from kitroll.parts import Step
from kitroll.permissions import PANES
from kitroll.runner import Completed
from kitroll.system_settings import SETTINGS

VIEWER = "com.example.viewer"
ON = "open System Settings > Privacy & Security > Full Disk Access. Then quit that app and open it again"


class Programs:
    def __init__(self, applications: Path) -> None:
        self.desktop = Desktop()
        self.desktop.running.append(install(applications, "Viewer", VIEWER))

    def run(self, args: Sequence[str], *, input: bytes = b"", timeout: float | None = None, **_: Any) -> Completed:
        return self.desktop.run(args, input=input, timeout=timeout)


@pytest.fixture
def programs(applications: Path) -> Programs:
    return Programs(applications)


@pytest.mark.parametrize(
    ("started_by", "name"),
    [
        (VIEWER, "Viewer"),
        ("com.example.gone", "the app that kitroll runs in, such as Terminal"),
        (None, "the app that kitroll runs in, such as Terminal"),
    ],
)
def test_it_names_the_app_that_kitroll_runs_in(
    started_by: str | None, name: str, programs: Programs, monkeypatch: pytest.MonkeyPatch
) -> None:
    if started_by:
        monkeypatch.setenv(STARTED_BY, started_by)
    assert how_to_turn_on(programs) == f"to turn it on for {name}, {ON}"
    assert what_it_allows() == "everything that runs in that app can then read your mail, messages and the like"
    # As the step for an app that somebody allowed it, since both are one step then
    todo, place = PANES["full_disk_access"].todo, PANES["full_disk_access"].place
    assert steps(programs, ["setting a", "setting b"]) == [
        Step(todo, f"for {name}, to get setting a, setting b", place),
        Step(todo, "only if everything that runs in that app may read your mail, messages and the like", place),
        Step(todo, "then quit that app and open it again", place),
    ]


def test_it_says_so_too_if_nothing_says_which_apps_run(programs: Programs, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(STARTED_BY, VIEWER)
    programs.desktop.fails = True
    assert how_to_turn_on(programs) == f"to turn it on for the app that kitroll runs in, such as Terminal, {ON}"


def test_over_ssh_it_is_a_switch_of_remote_login(programs: Programs, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(STARTED_BY, VIEWER)
    monkeypatch.setenv(OVER_SSH, "192.0.2.1 50000 192.0.2.2 22")
    assert how_to_turn_on(programs) == (
        "to turn it on for what runs over SSH, open System Settings > General > Sharing on the Mac's screen, click the "
        "(i) next to Remote Login, and turn on Allow full disk access for remote users. Then connect again"
    )
    assert what_it_allows() == "everything that runs over SSH can then read your mail, messages and the like"
    todo, place = "turn on Full Disk Access for what runs over SSH", SETTINGS["remote_login"].step.opens
    assert steps(programs, ["setting a", "setting b"]) == [
        Step(todo, "to get setting a, setting b", place),
        Step(
            todo,
            "in System Settings > General > Sharing on the Mac's screen, click the (i) next to Remote Login, and turn "
            "on Allow full disk access for remote users. Then connect again",
            place,
        ),
        Step(todo, "only if everything that runs over SSH may read your mail, messages and the like", place),
    ]
