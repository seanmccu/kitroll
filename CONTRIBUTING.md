# Contributing to kitroll

- **Bug reports and questions** are welcome, as an issue. Say which macOS you have, and paste what the command printed.
  It names your apps and files and shows values of settings, so take out what you don't want to share.
- **Attach the log** of a command that failed: its last line says where that is. It has no values of your settings and
  nothing of what is in your files, but it names them, so look through it first. [cli.md](docs/cli.md#the-log) says what
  is in it.
- **Small fixes** are welcome as a pull request right away.
- **Anything larger** starts as an issue, so you don't write something that doesn't fit. What is planned is in the
  [open issues](https://github.com/seanmccu/kitroll/issues).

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

The tests fail if they cover less than 99% of the lines and branches. To run only some of them, add `--no-cov`:
`uv run --locked pytest tests/test_cli.py --no-cov`. One test runs the real
[gitleaks](https://github.com/gitleaks/gitleaks), and is skipped where that isn't installed.

**The live test** (`tests/live`) runs kitroll with the real programs, as a set of scenarios:

```
uv run --locked python tests/live list   # what each scenario checks
uv run --locked python tests/live run    # run them, on a Mac in a VM
```

It changes the settings and apps of the Mac it runs on, so on one that isn't a VM, `run` stops with an error and changes
nothing. CI runs it on two Macs that do half each, with a job of its own for `new-mac`, which takes Homebrew away. How
to use it and how to add a scenario is in [live-test](.agents/skills/live-test/SKILL.md).

CI (`.github/workflows/ci.yml`) runs the same checks on macOS, runs kitroll from its built wheel, and scans
the whole history for secrets. It runs on every pull request into any branch, on every push to `main`, and weekly on
`main`. The live test (`.github/workflows/live.yml`) runs only on pull requests into `main`, weekly, and when somebody
starts it by hand. All jobs run on GitHub's runners. One job, `kitroll: all checks`, passes only when all the others
passed or were skipped; it's the check `main` requires. Renovate (`renovate.json`) opens weekly update PRs, grouped, for
versions at least 14 days old.

## Docs

PyPI shows the README too, where a link to a file in this repo doesn't work. So the README links to files by their full
URL, `https://github.com/seanmccu/kitroll/blob/main/<path>`. The other pages use relative links. `tests/test_docs.py`
checks the links to this repo, and that `docs/cli.md` has the commands, options and settings that the code has.

## Releases

`.github/workflows/release.yml` publishes to PyPI through trusted publishing, so no token is stored anywhere. Each
file carries a [PEP 740](https://peps.python.org/pep-0740/) attestation saying which repo, workflow and tag built it,
which PyPI shows and anyone can verify.

To release, push a tag `vX.Y.Z` matching the version in `pyproject.toml`, on a commit that is on `main` and passed CI
there. The workflow refuses any other. Only the repo's admins can push `v*` tags. The workflow runs in the `pypi`
environment, which only runs from `main` and `v*` tags.

`setup.sh` installs the newest release. So a change to it that needs a change in kitroll goes to `main` only once the
release that has it is out.

## Layout

| Path | What |
|---|---|
| `src/kitroll/` | the package; `cli.py` is the `kitroll` command, `defaults.toml` lists its own settings, and `macos-settings.toml` the macOS settings that it saves |
| `setup.sh` | the one command for a new Mac. `tests/test_setup.py` tests it, and runs shellcheck on it |
| `tests/` | its tests (pytest); `check_skills.py` checks the skills for coding agents |
| `tests/live/` | the live test, on a Mac in a VM; `test_live.py` tests its own parts |
| `.agents/skills/`, `.claude/skills/` | skills for coding agents working here: `live-test` |
| `.claude/settings.json` | keeps Claude Code from adding credit to itself in commits and pull requests |
| `README.md` | what kitroll is; PyPI shows it too |
| `docs/cli.md` | the command-line interface |
| `docs/settings-repo.md` | the files in a user's settings repo |
| `docs/new-mac.md` | the one command for a new Mac |
| `docs/several-macs.md` | how to use kitroll with several Macs, with an example |
| `docs/apps.md` | which apps and tools are saved, and how they are installed |
| `docs/macos-settings.md` | which macOS settings are saved, and when they take effect |
| `docs/app-settings.md` | which settings of other apps are saved, how an app exports them itself, and why to close it first |
| `docs/checklist.md` | what is left to a person, and why |
| `docs/full-disk-access.md` | what Full Disk Access is for, how to turn it on, and what works without it |
| `docs/design.md` | the design |
| `pyproject.toml`, `uv.lock` | the project, its tools, and their pinned versions |
| `.python-version` | the Python version uv uses (patch releases are taken as they come) |
| `AGENTS.md` | rules for coding agents working here |
| `CHANGELOG.md` | what changed for users in each release; a change they would notice adds a line under Unreleased |
| `SECURITY.md` | how to report a vulnerability privately |
| `LICENSE` | MIT |
| `.github/workflows/ci.yml` | CI |
| `.github/workflows/live.yml` | the live test, which CI calls and which can be started by hand |
| `.github/workflows/release.yml` | releases to PyPI |
| `.github/CODEOWNERS` | who approves changes |
| `renovate.json` | dependency updates |
