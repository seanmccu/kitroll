# Working on this repo

Rules for any coding agent changing this repo. `README.md` says what the project is, and
`CONTRIBUTING.md` how the repo is laid out.

## Build, test and lint

```
uv sync --locked
uv run --locked ruff check
uv run --locked ruff format --check
uv run --locked mypy
uv run --locked pytest
```

`pytest` also fails below 99% coverage. Add `--no-cov` when you run only some of the tests.

A change isn't done until all of these pass. CI runs them on every pull request; run them before you push.

**The live test** (`tests/live`) runs kitroll for real, on one of CI's Macs. A feature, or a change to what kitroll does
on a real Mac, adds or changes a scenario in the same pull request, and shows it failing with the code it tests turned
off. If a CI Mac can't show it, the pull request says why, and how it was checked by hand. The skill `live-test` has the
steps.

## Tests never change the Mac they run on

kitroll changes a Mac's settings and installs apps. Its tests run on the maintainer's own Mac too, so they never write a
real setting, and never install, update, remove, quit or start an app.

- **A throwaway home folder isn't enough.** `defaults` reads and writes the real account's settings, whatever `HOME`
  says.
- **Tests give the code a fake** in place of `defaults`, `brew`, `mas` and any other program that reads or changes the
  Mac. They do use real files and real git repos, in temporary folders. `conftest.py` puts a `defaults`, a `killall`,
  an `osascript`, an `open` and an editor that only fail in front of the real ones, for a test that forgets.
- **The live test runs only in a VM.** It uses the real programs, so it refuses any other Mac. Don't work around that.
- **Don't try a change out on the Mac you work on** with a command that writes a setting, installs something or quits an
  app. Ask the maintainer first.

## Code

- Python 3.14 or newer, fully typed: mypy runs in strict mode on `src/` and `tests/`.
- Every change in behavior comes with a test that fails without it.
- Keep functions small and side effects at the edges: the command line in `cli.py`, logic elsewhere, so tests need no
  terminal and no network.
- **Only `cli.py` prints** (ruff's `T20` fails a `print` elsewhere). A command adds what it found or did to the `Report`
  it gets, which goes to standard output. `_show` is for a result that isn't a report, such as JSON, and `_message` for
  a message about the run, on standard error. An error is raised as a `KitrollError`.
- **Only `runner.py` runs programs** (ruff's `TID251` fails an import of `subprocess` elsewhere). Code that needs one
  takes a `Runner`, and its tests pass a fake.
- **A log never has a value:** not of a setting, not in a program's output, input or environment, and not in a config
  file's text. Pass an argument with a value in it as `Hidden(...)`, a value in a report as its `value`, and one in an
  error as `unlogged`. A module logs through `logging.getLogger(__name__)`, and only `cli.py` starts the log.
- A new setting of kitroll's own goes in `defaults.toml`, `settings.py` and `docs/cli.md`. A macOS setting that kitroll
  saves goes in `macos-settings.toml` and `docs/macos-settings.md`.
- **A part of a Mac's setup,** such as apps or config files, is a module of its own that does what `Part` in `parts.py`
  says, and is in the list in `all_parts.py`. The core (`compare.py`) knows no part by name, so a new one doesn't change
  it. `docs/design.md` says why.
- Standard library first. A new dependency goes through `uv add` (or `uv add --dev`), which pins it in `uv.lock`;
  say why it's needed in the pull request.

## Keep it reproducible

- Pin everything: dependencies through `uv.lock` (`exclude-newer` keeps them at least 14 days old), GitHub Actions
  by commit. `.python-version` names the Python version without the patch: patch releases are only fixes, and
  the checks depend on the tools in `uv.lock`, not on them.
- Don't edit `.github/workflows/`: the agents' GitHub Apps can't push workflow changes. If CI needs a change,
  say what and why in the pull request and the maintainer makes it.

## Never

- Commit secrets, keys, tokens or private data. CI runs a secret scan over the whole history, and a secret stays in
  the history even after a later commit removes it. Keep local secrets in `.env` (git-ignored).
- Push to `main` or merge your own pull request.

## Commits and pull requests

- One logical change per commit. The subject says what changed; the body says why and how it was checked.
- No credit to an AI tool: no `Co-Authored-By` trailer on a commit and no "Generated with" line in a pull request or an
  issue. A squash merge copies both into `main`. `.claude/settings.json` turns Claude Code's own lines off.
- Update `README.md`, `CONTRIBUTING.md` and the pages in `docs/` in the same change when commands, layout or behavior
  they describe change. The README links to files by their full URL, since PyPI shows it too.
- Write docs and messages in plain, direct language.

## Agent skills

- A skill for agents that work on this repo (the steps for one kind of task) goes in `.agents/skills/<name>/SKILL.md`,
  and links to the docs instead of repeating them. `live-test` is one.
- Claude Code reads only `.claude/skills/`, which holds a pointer to each. Write the pointers with
  `uv run --locked python tests/check_skills.py --fix`. `pytest` fails if one is missing or doesn't match.
