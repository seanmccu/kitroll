# Contributing to kitroll

kitroll is being rebuilt, and nothing has been released. What is planned is in the
[open issues](https://github.com/seanmccu/kitroll/issues).

- **Questions and ideas** are welcome, as an issue.
- **A change** starts as an issue too, so you don't write something that doesn't fit.

One person maintains this, so an answer can take a while. Report a vulnerability privately: [SECURITY.md](SECURITY.md).

[AGENTS.md](AGENTS.md) has the rules for a change, for people and agents alike.

## Working on it

Needs [uv](https://docs.astral.sh/uv/). It installs the newest patch of the Python version in `.python-version` and
the tools pinned in `uv.lock`.

```
uv sync --locked                      # install
uv run --locked kitroll --help        # run
uv run --locked pytest                # tests, in parallel (-n 0 runs them one at a time), with their coverage
uv run --locked ruff check            # lint
uv run --locked ruff format           # format; CI runs it with --check
uv run --locked mypy                  # types
```

`--locked` stops if `uv.lock` doesn't match `pyproject.toml`, as CI does.

The tests fail if they cover less than 95% of the lines and branches. To run only some of them, add `--no-cov`:
`uv run --locked pytest tests/test_cli.py --no-cov`. One test runs the real
[gitleaks](https://github.com/gitleaks/gitleaks), and is skipped where that isn't installed.

CI (`.github/workflows/ci.yml`) runs the same checks on Linux and macOS, runs kitroll from its built wheel, and scans the
whole history for secrets. It runs on every pull request into any branch, and on every push to `main` and to
`feature/**` branches. While this repo is private, its jobs run on the maintainer's machines through
[runshed](https://github.com/seanmccu/runshed). One job, `kitroll: all checks`, passes only when all the others passed or
were skipped; it's the check `main` requires. Renovate (`renovate.json`) opens weekly update PRs, grouped, for versions
at least 14 days old.

## Docs

PyPI shows the README too, where a link to a file in this repo doesn't work. So the README links to files by their full
URL, `https://github.com/seanmccu/kitroll/blob/main/<path>`. The other pages use relative links.

## Releases

There is none yet. `.github/workflows/release.yml` only holds the name on PyPI: run by hand, it publishes a 0.0.0 with
nothing in it but the name and description. It uses trusted publishing, so no token is stored anywhere, and runs in the
`pypi` environment. Releases from a `v*` tag come with 0.1.0.

## Layout

| Path | What |
|---|---|
| `src/kitroll/` | the package; `cli.py` is the `kitroll` command, and `defaults.toml` lists the settings |
| `tests/` | its tests (pytest); `check_skills.py` checks the skills for coding agents |
| `README.md` | what kitroll is; PyPI shows it too |
| `docs/cli.md` | the command-line interface |
| `docs/settings-repo.md` | the files in a user's settings repo |
| `docs/design.md` | the design |
| `pyproject.toml`, `uv.lock` | the project, its tools, and their pinned versions |
| `.python-version` | the Python version uv uses (patch releases are taken as they come) |
| `AGENTS.md` | rules for coding agents working here |
| `CHANGELOG.md` | what changed for users in each release; a change they would notice adds a line under Unreleased |
| `SECURITY.md` | how to report a vulnerability privately |
| `LICENSE` | MIT |
| `.github/workflows/ci.yml` | CI |
| `.github/workflows/release.yml` | holds the name on PyPI |
| `.github/CODEOWNERS` | who approves changes |
| `renovate.json` | dependency updates |
