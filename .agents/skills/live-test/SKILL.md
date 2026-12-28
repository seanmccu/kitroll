---
name: live-test
description: Test kitroll for real, with the real git, gitleaks and Homebrew, on a Mac that is thrown away, and add scenarios to that test. Use with a new feature or a change to what kitroll does on a real Mac, when the live test failed in CI, or when asked for a live or end-to-end test. Not for the unit tests, which are pytest.
---

# Test kitroll live

`pytest` gives kitroll fakes. [tests/live](../../../tests/live) runs it for real, as a set of scenarios, each in a file
of its own in [tests/live/scenarios](../../../tests/live/scenarios). `list` works on any computer and shows what each
one checks:

```
uv run --locked python tests/live list
```

**`run` works only on a Mac in a VM,** which is thrown away afterwards. Settings and apps belong to the whole Mac,
whatever the home folder is, so on any other computer it stops with an error before it does anything. Never work around
that, also not by calling a scenario another way.

## Run it

CI's job `live` runs the scenarios against the wheel it builds: on each pull request into `main`, and weekly on `main`.
Two Macs do half of them each. `new-mac` needs a Mac of its own, so it is in a job next to them. Pushes and pull
requests into other branches skip all of these. For any other branch, push it and start the live test by hand, with one
scenario or, without `-f`, with all that can share a Mac:

```
gh workflow run live.yml --ref <branch> -f scenario=<scenario>
```

For a trial, or a run with the code turned off, name its scenario: one takes a few minutes, and all of them much longer.

In a VM of your own, `uv run --locked python tests/live run` tests this checkout's kitroll:

| Option | What it does |
|---|---|
| `--only <scenario>` | runs only this one. Can be repeated. One that needs a Mac of its own runs only this way: it takes Homebrew away |
| `--part 1/2` | runs only the first half of those that can share a Mac, by name. `2/2` runs the others |
| `--kitroll <wheel>` | tests the kitroll in a wheel, such as one that `uv build --wheel` makes, in place of this checkout's |
| `--keep` | keeps each scenario's folder, also if it passed |

The run installs what the scenarios need with Homebrew.

- **`FAIL`** is a bug, in kitroll or in the test. The other scenarios still run. The scenario's folder stays, and CI
  keeps it as the artifact `failed-scenarios-part-<number>`, or `failed-scenarios-<scenario>` from a run of one: `home`
  is the home folder, with kitroll's logs in `.kitroll/logs`, `server` has the settings repo, and `kitroll.txt` is what
  kitroll showed. In a scenario with more Macs, each other one has its home folder next to `home`, and each line in
  `kitroll.txt` with a command starts with the folder it ran in.
- **`SKIP`** says why this Mac can't show what the scenario checks.
- **If the weekly run fails and `main` didn't change,** something new in Homebrew, an app or macOS broke kitroll or the
  test. The report at the end of the run has the versions.

## What a scenario gets

A new home folder, and a new settings repo, `world.url`, which git is signed in to. The repo is on the disk, behind a
small HTTPS server that asks for a sign-in: kitroll takes no repo that is only a folder, and checks that this one is
private as it does for a user. Rust's toolchain is the one of the Mac it runs on (`RUSTUP_HOME`): Homebrew asks `cargo`
what it installed, and in a new home folder that downloads all of Rust.

`world.another(name)` is another Mac with the same settings repo, for a scenario that needs several. It has a home
folder of its own, so its own config files and its own kitroll. But it is the same VM, so the settings and apps are
shared: change them to what the other Mac has before the scenario goes on with it. `several_macs.py` is an example.

`world.uses(kitroll)` runs another kitroll from then on. `update.py` starts with the last release from PyPI, and then
installs the kitroll under test in its place, as an update does.

`world.kitroll(..., typed="n\n")` runs kitroll with somebody at a terminal who types that. Without `typed` nobody is
there to answer, so a command that asks needs its option, such as `--no-confirm`. For what a user does in their editor,
set git's `core.editor` to a command: `choosing_what_to_save.py` is an example.

After each scenario the test checks that the kitroll under test is what ran, that no planted secret is in the settings
repo or a log, that no log has a line of a file that `world.write` wrote, and that no app was removed. It checks all
Macs that the scenario made.

## Add a scenario

1. **Write a module in `tests/live/scenarios`,** with a docstring that says what it checks and a function
   `run(world, results)`. `config_files.py` is an example. Nothing else has to name it.
2. **Set up its own start,** and rely on nothing that another scenario left. They run one after the other on one Mac and
   share its settings and apps. If the others can't go on after it, it needs a Mac of its own: put `ALONE = True` in the
   module, and say in the pull request that CI needs a job for it.
3. **Check what kitroll did, not what it printed:** the Mac, the settings repo and `status --json`. The text on the
   screen can change in any version.
4. **Check that a second `save` and `apply` find nothing to do.**
5. **Put what it needs from Homebrew in `NEEDS`** in `machines.py`. Raise `Skip` for what no VM has, such as a sign-in
   to the App Store.
6. **Use only made-up values,** and `TOKEN` in `machines.py` for a secret.
7. **See it fail.** On a temporary branch, turn off the code that it tests, push it and start the workflow by hand. It
   has to fail on the checks of that code. Delete the branch, and link the run in the pull request.

## Report it

The run ends with a report, which is also on the page of the CI run: the versions, what passed, what was skipped and
why, what wasn't run, and the time of each scenario. Put it in the pull request. Add which code was turned off to see
the scenario fail, and what was checked by hand because a VM can't show it.
