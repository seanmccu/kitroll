# Apps and command-line tools

Homebrew installs them, and kitroll keeps the list: a `Brewfile` in this Mac's folder of the
[settings repo](settings-repo.md). A change to what is on this page changes it in the same pull request.

## What is saved

A save writes down what Homebrew says is on this Mac (`brew bundle dump`):

| Item | What it is | Homebrew needs, on the `PATH` |
|---|---|---|
| `cask viewer` | an app | |
| `brew gh` | a command-line tool, if you asked for it. What only came along with another isn't listed | |
| `tap you/tap` | another place that Homebrew gets apps from | |
| `mas CotEditor` | an app from the App Store | `mas` |
| `vscode ms-python.python` | an extension of VS Code or an editor made from it | its command, such as `code` |
| `uv ruff` | a tool that uv installed | `uv` |
| `npm typescript` | a package that npm installed for the whole Mac | `npm` |
| `cargo ripgrep`, `go ...`, `krew ...` | what these installed | `cargo`, `go`, `kubectl-krew` |

- **Homebrew says nothing if it can't ask one of those programs,** and its items are missing from the list. kitroll
  then doesn't take them for removed: they stay in the repo and wait, with the reason.
- **Apps that you installed by hand aren't saved yet.** That comes with
  [#14](https://github.com/seanmccu/kitroll/issues/14).

To leave one out, add its name to `skip` in [`kitroll.toml`](settings-repo.md#kitrolltoml).

## What an apply does

- **It gives Homebrew only what is missing on this Mac.** An app that is here isn't installed again or upgraded,
  unless a new one can't do without a newer version of it.
- **It never uninstalls an app.** One that is here and not in the repo is listed as not saved. That is also so if
  Homebrew is set to clean up after an install: see [the design](design.md#homebrew-installs-the-apps).
- **One app that fails doesn't stop the others.** It waits for the next apply, and kitroll shows what Homebrew said.
- **It may ask for the administrator's password.** Apps that come as an installer package need it, and so do apps from
  the App Store. Without a terminal nobody can answer, so those fail and wait.
- **For the App Store, somebody has to be signed in.** If not, its apps wait, and the rest goes on.

## Versions aren't pinned

An apply installs the newest version. Homebrew has only that one of most apps, and many update themselves, so a pinned
version wouldn't stay.
