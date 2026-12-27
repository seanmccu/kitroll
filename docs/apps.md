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
- **`mas` can leave out an app that is there.** It asks Spotlight, which may not have indexed the app yet, such as after
  an upgrade of macOS. So an app from the App Store waits too if `/Applications` has one by its name with a receipt of
  the App Store. If `mas` lists none at all, one with any name is enough.
- **An app can have another name by now.** Homebrew renames casks and tools, such as `docker` to `docker-desktop`, and
  the name of an app in the App Store can change. The repo keeps the name that it has, and a restore installs it by
  that. kitroll knows it again by its id in the App Store, or by the old names that Homebrew keeps on the disk. Homebrew
  has none there for other people's taps, or for a cask that became a tool. Such an app is a new one to kitroll, and a
  save adds it by its new name. If the old name waits, take its line out of the `Brewfile` on GitHub.
- **kitroll itself isn't saved,** though it is a tool of uv. [`setup.sh`](new-mac.md) installs it on a new Mac, and a
  restore there would put back the one that this Mac had. A line with it in a `Brewfile` doesn't count.
- **What has a sign-in in an address isn't saved,** such as a tap, or a tool that cargo installed from git. Whatever is
  before the `@` of a web address can be a password or a token, also a name alone. `kitroll status` names the item. Let
  git sign in by itself, such as with a credential helper or `gh auth setup-git`. Then install a tool again from the
  address without the sign-in, and for a tap set that:

  ```
  git -C "$(brew --repository you/tap)" remote set-url origin https://example.com/you/tap.git
  ```

  If the repo has the item already, by an address without a sign-in, it stays there. An address for SSH is fine, such as
  `git@example.com:you/tap.git`.
- **A sign-in that the repo has from before leaves the `Brewfile` with the next save,** but git's history keeps it. So
  change that password, or revoke the token. A restore doesn't use it either: to add the item is a step of
  [the checklist](checklist.md) until that save.
- **The token in `HOMEBREW_GITHUB_API_TOKEN` isn't saved either.** Homebrew writes the name of the variable in its
  place. On a Mac where Homebrew doesn't have that variable, the tap waits and the others are installed.

In lists, what Homebrew is told about an item comes after its name, such as `trusted: true` or where a tap or a tool of
uv is from: `tap you/tap: new: "https://example.com/you/tap.git", trusted: true`. A tap without an address is
`https://github.com/you/homebrew-tap`, and a sign-in is shown as `***`.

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

## What a restore does

- **It gives Homebrew only what is missing on this Mac.** An app that is here isn't installed again or upgraded,
  unless a new one can't do without a newer version of it.
- **It never uninstalls an app.** One that is here and not in the repo is listed as not saved. That is also so if
  Homebrew is set to clean up after an install: see [the design](design.md#homebrew-installs-the-apps).
- **It takes only lines as `brew bundle dump` writes them.** A `Brewfile` is Ruby, so any other line could run a
  command. Homebrew never gets such a line, also not one with an option that dump doesn't write, such as `greedy` or
  `postinstall`. It stays in the repo, and is a step of [the checklist](checklist.md): `Brewfile line 3`, with the line
  itself. Correct it or remove it there, and commit and push that. The other apps are installed.
- **An app, a package or a tap is code itself.** Homebrew runs it, and
  [the approval of commands](design.md#a-command-is-shown-before-it-runs) doesn't cover it. So look at the list before
  you say yes, above all at a tap that you don't know.
- **One app that fails doesn't stop the others.** It waits for the next restore, and kitroll shows what Homebrew said.
- **It may ask for the administrator's password.** Apps that come as an installer package need it, and so do apps from
  the App Store. Without a terminal nobody can answer, so they fail and wait.
- **For the App Store, somebody has to be signed in.** Nothing tells kitroll whether that is so, and without it `mas`
  would wait for a sign-in and hold up all the rest. So a restore with apps from there asks. After a no they wait, and
  the rest goes on. As long as one waits, to sign in is the first step of [the checklist](checklist.md), which opens the
  App Store.
- **With `--no-confirm` or without a terminal nobody is asked,** so apps from the App Store always wait then. Run
  `kitroll restore` at a terminal for them.
- **Apps from the App Store come after the other apps.** If you said yes and it hangs there all the same, such as after
  a Cancel in the window for the sign-in, press Ctrl+C, run `kitroll restore` again and answer no.

## Versions aren't pinned

A restore installs the newest version. Homebrew has only that one of most apps, and many update themselves, so a pinned
version wouldn't stay.
