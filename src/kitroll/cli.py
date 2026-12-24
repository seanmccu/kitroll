"""The kitroll command."""

import argparse

from kitroll import __version__

DESCRIPTION = (
    "Save how a Mac is set up in a private git repo of your own, and set up another Mac from it. "
    "kitroll is being rebuilt, and has no commands yet."
)


def parser() -> argparse.ArgumentParser:
    # Without abbreviations: a script that uses --vers for --version would break once another option starts with --vers
    p = argparse.ArgumentParser(prog="kitroll", description=DESCRIPTION, allow_abbrev=False)
    p.add_argument("--version", action="version", version=f"kitroll {__version__}")
    return p


def main(argv: list[str] | None = None) -> int:
    p = parser()
    p.parse_args(argv)
    p.print_help()
    return 0
