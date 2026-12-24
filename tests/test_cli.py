"""The command line."""

import runpy
import sys
from importlib.metadata import version

import pytest

from kitroll import __version__
from kitroll.cli import main


def test_the_version_is_the_installed_packages() -> None:
    assert __version__ == version("kitroll")


def test_version_prints_the_name_and_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as stop:
        main(["--version"])
    assert stop.value.code == 0
    assert capsys.readouterr().out == f"kitroll {__version__}\n"


def test_help_says_what_kitroll_is(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as stop:
        main(["--help"])
    assert stop.value.code == 0
    out = capsys.readouterr().out
    assert out.startswith("usage: kitroll")
    assert "how a Mac is set up" in out


def test_no_arguments_prints_the_help(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == 0
    assert capsys.readouterr().out.startswith("usage: kitroll")


@pytest.mark.parametrize("argument", ["--vers", "capture"])
def test_what_kitroll_doesnt_know_is_wrong_usage(argument: str, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as stop:
        main([argument])
    assert stop.value.code == 2
    printed = capsys.readouterr()
    assert printed.out == ""
    assert f"kitroll: error: unrecognized arguments: {argument}" in printed.err


def test_it_runs_as_a_module(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(sys, "argv", ["kitroll"])
    with pytest.raises(SystemExit) as stop:
        runpy.run_module("kitroll", run_name="__main__")
    assert stop.value.code == 0
    assert capsys.readouterr().out.startswith("usage: kitroll")
