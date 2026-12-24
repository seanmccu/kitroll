# kitroll's command-line interface

This is kitroll's interface: its commands, options, output and exit codes. A change to it changes this file in the same
pull request. Why kitroll works the way it does is in [design.md](design.md).

kitroll has no commands yet. `kitroll` alone prints the help.

## Options

| Option | What it does |
|---|---|
| `--version` | prints `kitroll <version>` and exits |
| `--help` | prints the help and exits |

An option can't be shortened: `--vers` is an error.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | done |
| 2 | wrong usage, such as an unknown option |
