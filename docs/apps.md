# Apps and command-line tools

Homebrew installs them, and kitroll keeps the list: a `Brewfile` in this Mac's folder of the
[settings repo](settings-repo.md). What Homebrew doesn't have is in `checklist.toml` there. A change to what is on this
page changes it in the same pull request.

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

To leave one out, add its name to `skip` in [`kitroll.toml`](settings-repo.md#kitrolltoml).

## Apps you installed by hand

kitroll looks in `/Applications` and one folder deeper for apps that Homebrew didn't install. Apple's own don't count.

| The app | kitroll |
|---|---|
| has a cask | saves it as that cask, so the next Mac gets it from Homebrew. The app on this Mac stays as it is |
| has no cask | saves its name, as `app com.example.viewer`. On the next Mac, downloading it is left to you: it is a step of [the checklist](checklist.md), and waits until it is there |
| is from the App Store | leaves it to `mas`. Without that, `kitroll status` says to install it |

- **An app doesn't say where it came from,** so write down the page to download it from. `kitroll status` names the apps
  that lack one. It goes in `kitroll.toml`:

  ```toml
  [app."com.example.viewer"]
  download = "https://example.com/download"
  ```

- **The cask is found by the app's identifier and name,** in the list of all casks that Homebrew keeps on the disk.
  kitroll has no list of apps, and doesn't use the network for this. If it can't read that list, it leaves the apps
  alone and says so.
- **Homebrew's list has no casks from other people's taps.** Install such an app from the tap once, and it is saved like
  any other.

## Tools with an installer of their own

Some tools put themselves in `~/.local/bin`, and nothing knows how to install them again. `kitroll status` names them,
as `tool claude`, and doesn't save them. Get the tool from Homebrew instead, list it under `files` if it is a script of
yours, or add it to `skip`.

## What an apply does

- **It gives Homebrew only what is missing on this Mac.** An app that is here isn't installed again or upgraded,
  unless a new one can't do without a newer version of it.
- **It never uninstalls an app.** One that is here and not in the repo is listed as not saved. That is also so if
  Homebrew is set to clean up after an install: see [the design](design.md#homebrew-installs-the-apps).
- **One app that fails doesn't stop the others.** It waits for the next apply, and kitroll shows what Homebrew said.
- **It may ask for the administrator's password.** Apps that come as an installer package need it, and so do apps from
  the App Store. Without a terminal nobody can answer, so those fail and wait.
- **For the App Store, somebody has to be signed in.** If not, its apps wait, and the rest goes on. As long as one
  waits, to sign in is the first step of [the checklist](checklist.md), which opens the App Store.

## Versions aren't pinned

An apply installs the newest version. Homebrew has only that one of most apps, and many update themselves, so a pinned
version wouldn't stay.
