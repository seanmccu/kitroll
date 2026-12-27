"""The links in the docs work, and docs/cli.md has what the code has. PyPI shows the README too, and there only full
URLs work."""

import argparse
import pkgutil
import re
from importlib import import_module
from pathlib import Path
from urllib.parse import unquote

import pytest

import kitroll
from kitroll import app_commands
from kitroll.cli import parser
from kitroll.home import Home
from kitroll.settings import PREFIX, env_name, load

ROOT = Path(__file__).resolve().parents[1]
ON_GITHUB = "https://github.com/seanmccu/kitroll/blob/main/"
FOLDERS = ("", "docs/", ".agents/skills/*/", ".claude/skills/*/")
PAGES = sorted(page for folder in FOLDERS for page in ROOT.glob(f"{folder}*.md"))
CLI = ROOT / "docs/cli.md"

LINK = re.compile(r"\]\(([^()\s]+)\)")
FENCE = re.compile(r"^( *)(`{3,})[^\n]*\n.*?^\1\2 *$", re.MULTILINE | re.DOTALL)


def prose(page: Path) -> str:
    """A page without its code blocks."""
    return FENCE.sub("", page.read_text(encoding="utf-8"))


def anchors(page: Path) -> set[str]:
    """What a link can name after the #: GitHub's name for each heading."""
    titles = re.findall(r"^#+ (.+)$", prose(page), re.MULTILINE)
    # A link in a heading counts as its text
    plain = (re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", title) for title in titles)
    return {re.sub(r"[^\w\- ]", "", title.strip().lower()).replace(" ", "-") for title in plain}


def problem(page: Path, link: str) -> str | None:
    """Why a link to this repo doesn't work. None if it does, or leads somewhere else."""
    if link.startswith(ON_GITHUB):
        path, _, anchor = link.removeprefix(ON_GITHUB).partition("#")
        target = ROOT / unquote(path)
    elif "://" in link:
        return None
    else:
        path, _, anchor = link.partition("#")
        target = page.parent / unquote(path) if path else page
        if path and page.name == "README.md":
            return "PyPI needs the full URL"
    if not target.exists():
        return "no such file"
    if anchor and anchor not in anchors(target):
        return "no such heading"
    return None


@pytest.mark.parametrize("page", PAGES, ids=lambda page: page.relative_to(ROOT).as_posix())
def test_every_link_to_this_repo_works(page: Path) -> None:
    links = LINK.findall(re.sub(r"`[^`\n]+`", "", prose(page)))
    assert {link: why for link in links if (why := problem(page, link))} == {}


@pytest.mark.parametrize(
    ("link", "why"),
    [
        ("docs/cli.md", "PyPI needs the full URL"),
        (f"{ON_GITHUB}docs/no-such-page.md", "no such file"),
        (f"{ON_GITHUB}docs/cli.md#no-such-heading", "no such heading"),
        ("#no-such-heading", "no such heading"),
        (f"{ON_GITHUB}docs/cli.md#exit-codes", None),
        ("#set-up-a-new-mac", None),
        ("https://example.com/no-such-page", None),
    ],
)
def test_a_link_that_doesnt_work_is_found(link: str, why: str | None) -> None:
    assert problem(ROOT / "README.md", link) == why


def table(heading: str) -> list[list[str]]:
    """The cells of each row of the table under a heading of docs/cli.md."""
    under = prose(CLI).split(f"\n{heading}\n")[1].split("\n#")[0]
    rows = [line.strip("|").split("|") for line in under.splitlines() if line.startswith("|")]
    return [[cell.strip() for cell in row] for row in rows[2:]]


def commands() -> dict[str, argparse.ArgumentParser]:
    [found] = [action for action in parser()._actions if isinstance(action, argparse._SubParsersAction)]
    return dict(found.choices)


def options(command: argparse.ArgumentParser) -> dict[str, argparse.Action]:
    return {name: action for action in command._actions for name in action.option_strings if name.startswith("--")}


def usage(name: str) -> str:
    """How docs/cli.md writes a command: with its own arguments, and not the options that every command has."""
    words = [f"kitroll {name}"]
    for action in commands()[name]._actions:
        if action.option_strings:
            [option] = action.option_strings[-1:]
            if option in options(parser()):
                continue
            value = "" if action.nargs == 0 else f" {action.metavar or action.dest.upper()}"
            again = " ..." if isinstance(action, argparse._AppendAction) else ""
            words.append(f"[{option}{value}{again}]")
        else:
            words.append(f"[{action.metavar}]" if action.nargs == "?" else str(action.metavar))
    return " ".join(words)


def test_the_cli_page_has_every_command() -> None:
    rows = [f"[`kitroll {name}`](#{name})" for name in commands()]
    assert [row[0] for row in table("## Commands")] == rows


@pytest.mark.parametrize("name", commands())
def test_the_cli_page_has_the_arguments_of_each_command(name: str) -> None:
    assert f"\n### {name}\n\n```\n{usage(name)}\n```\n" in CLI.read_text(encoding="utf-8")


def test_the_cli_page_has_the_options_of_every_command() -> None:
    documented = {row[0].strip("`").split()[0] for row in table("## Options on every command")}
    assert documented == set(options(parser()))
    for command in commands().values():
        assert documented <= set(options(command))


def test_the_cli_page_has_every_setting(tmp_path: Path) -> None:
    rows = [[f"`{setting.key}`", f"`{env_name(setting.key)}`"] for setting in load(Home(tmp_path), {}).all]
    assert [row[:2] for row in table("## Settings")] == rows


def other_variables() -> set[str]:
    """Each environment variable of kitroll's own that a module has a name for, beside those of the settings."""
    modules = [
        import_module(f"kitroll.{m.name}") for m in pkgutil.iter_modules(kitroll.__path__) if m.name != "__main__"
    ]
    values = [value for module in modules for value in vars(module).values() if isinstance(value, str)]
    return {value for value in values if re.fullmatch(rf"{PREFIX}[A-Z_]+", value)}


def documented_variables() -> set[str]:
    return {row[0].strip("`") for row in table("### Other environment variables")}


def test_the_cli_page_has_every_other_environment_variable() -> None:
    assert documented_variables() - {app_commands.VARIABLE} == other_variables() - {app_commands.VARIABLE}


# The page is written once the audit's other fixes are in. Then this goes, and the test above compares all of them
@pytest.mark.xfail(strict=True, reason="docs/cli.md gets its row for KITROLL_FILE later")
def test_the_cli_page_has_the_variable_of_an_apps_commands() -> None:
    assert app_commands.VARIABLE in documented_variables()
