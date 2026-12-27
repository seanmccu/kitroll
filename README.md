# kitroll

**Save how your Mac is set up, and set up another one from it.**

> **kitroll is being rebuilt, and nothing has been released.** This page says what it will be. So far it saves
> apps and their settings, config files and the most common macOS settings. The plan and its order are in
> [0.1.0: set up a clean Mac in 20 minutes](https://github.com/seanmccu/kitroll/issues/9).

A new Mac takes hours to set up: the apps, the settings in every pane, each app's own settings, the config files.
kitroll will save all of that in a private git repo of your own, and set up another Mac from it. The goal for 0.1.0 is a
clean Mac in 20 minutes, not counting large downloads.

- **Apps and command-line tools,** installed again by Homebrew.
- **macOS settings,** such as the Dock and its apps, Finder, keyboard shortcuts and the trackpad, without picking them
  one by one. Terminal's profiles too.
- **App settings,** for any app that keeps them where macOS expects them or that can export them itself.
- **Config files** you name, such as `.zprofile` and `.gitconfig`.
- **A checklist** for what only you can do, such as privacy permissions and signing in.

**Every Mac is separate.** Each has its own complete folder in the repo, and takes something from another Mac only when
you choose it.

**Nothing runs by itself.** You start each save and each restore, and both show what would change and ask first.

**What it needs:** a Mac with Apple silicon, and macOS 26 or newer.

**What it's not for:** Windows and Linux, documents and photos, and passwords, licenses or any other secret.

## Set up a new Mac

One command in Terminal, for a Mac that your settings repo has: it was wiped, or takes the place of an old one.

```
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/seanmccu/kitroll/main/setup.sh)" setup https://github.com/you/my-macs.git --name desktop
```

It installs Homebrew, git, kitroll and what that needs, signs in to GitHub, and restores the Mac called `desktop`. It
asks before it changes your setup. If it stops, run it again: it goes on from there.
[docs/new-mac.md](https://github.com/seanmccu/kitroll/blob/main/docs/new-mac.md) says what each step does, what differs
over SSH, and what to run while this repo is private.

## Start

**Your first Mac** needs a private git repo of your own, which can be empty, and what kitroll needs. The command above
installs that if you leave out what comes after `setup`. By hand, it is [Homebrew](https://brew.sh), git, signed in to
where your repos are, and [gitleaks](https://github.com/gitleaks/gitleaks), which looks for secrets before every save.

**Add this Mac to the settings repo as a new one:**

```
kitroll add https://github.com/you/my-macs.git
```

It asks what this Mac is called, and opens a list of what is on it in your editor. Delete the lines of what it shouldn't
save. After a yes, the rest goes to a folder for this Mac in the repo. List the config files you want to keep in
`~/.kitroll/repo/machines/<name>/kitroll.toml`, such as `files = [".zprofile", ".gitconfig"]`.

**Restore a Mac from the repo,** after it was wiped, or on a new one in its place:

```
kitroll restore https://github.com/you/my-macs.git --name desktop
```

It takes over that Mac's name and folder, lists what that has, and brings it to this Mac after a yes. Then it goes
through what is left to you. For a new Mac that is only much like another one, add it and take over what you choose.
[docs/several-macs.md](https://github.com/seanmccu/kitroll/blob/main/docs/several-macs.md) has an example.

From then on:

| Command | What it does |
|---|---|
| `kitroll status` | shows what differs, what waits for a restore and what isn't saved |
| `kitroll save` | saves what changed on this Mac to the repo |
| `kitroll restore` | changes this Mac to what the repo has for it |
| `kitroll compare` | shows what differs from another Mac in the repo, and takes over what you choose |
| `kitroll checklist` | goes through what only you can do, such as apps to download, to close or to allow something, and opens the right place for each step |

`save` and `restore` list what they would change, and ask first. What a restore replaces is kept in `~/.kitroll/backup`.
[docs/cli.md](https://github.com/seanmccu/kitroll/blob/main/docs/cli.md) has every command and option.

**Apps aren't pinned.** A restore installs the newest version of what is missing. It uninstalls nothing, and leaves the
apps that are there as they are.

**Close your apps before a save or a restore.** Some store a change only as they quit. And kitroll never quits an app:
it names the ones that run, and their settings wait until you have closed them.

## What it doesn't save

By design, and `kitroll status` can't point these out to you:

- **Secrets:** passwords, keys, tokens and licenses. kitroll refuses files that usually hold them, such as everything in
  `.ssh`, and saves nothing while gitleaks finds one.
- **Documents, photos and other files of your own.** That is what a backup is for.
- **Config files you didn't list.** `kitroll status` names the usual ones it sees, not every file there is.
- **macOS settings that aren't on kitroll's list.**
  [macos-settings.md](https://github.com/seanmccu/kitroll/blob/main/docs/macos-settings.md) has every one that is.
- **Settings of Apple's other apps,** such as Mail and Calendar. The list has those of Finder and Terminal, and one of
  TextEdit's.
- **Safari's settings, and which of its extensions are on.** The settings are few and quick to set by hand. Between Macs
  with one Apple Account, iCloud syncs bookmarks, tabs, history and profiles, and "Share across devices" in Safari's
  Extensions settings turns on the same extensions.
- **What an app keeps in a place of its own,** such as a database, unless you add the commands with which the app
  exports and imports it. kitroll shows them before it runs them on a Mac. Without them, it saves what is where macOS
  expects it, but for what looks private or like the app's own state. `kitroll status` names the apps that it found
  nothing of, with where to look.
  [app-settings.md](https://github.com/seanmccu/kitroll/blob/main/docs/app-settings.md) says how to tell, and what you
  can do.
- **FileVault and the Mac's name.** macOS sets both by itself too, so kitroll can't tell what you chose.

Some things are saved and never set, since only you can or should: power, Remote Login, Screen Sharing, the firewall,
and what you allowed an app, such as Accessibility, Full Disk Access or a system extension. Where a Mac differs,
`kitroll checklist` says what to do.

## Docs

| Page | What it's for |
|---|---|
| [cli.md](https://github.com/seanmccu/kitroll/blob/main/docs/cli.md) | the command-line interface |
| [new-mac.md](https://github.com/seanmccu/kitroll/blob/main/docs/new-mac.md) | the one command for a new Mac: its steps, its questions, and how it goes over SSH |
| [apps.md](https://github.com/seanmccu/kitroll/blob/main/docs/apps.md) | which apps and tools are saved, and how they are installed |
| [macos-settings.md](https://github.com/seanmccu/kitroll/blob/main/docs/macos-settings.md) | which macOS settings are saved, and when they take effect |
| [app-settings.md](https://github.com/seanmccu/kitroll/blob/main/docs/app-settings.md) | which settings of other apps are saved, how, and why to close your apps first |
| [checklist.md](https://github.com/seanmccu/kitroll/blob/main/docs/checklist.md) | what is left to you on a new Mac, and why |
| [full-disk-access.md](https://github.com/seanmccu/kitroll/blob/main/docs/full-disk-access.md) | what Full Disk Access is for, how to turn it on, and what works without it |
| [settings-repo.md](https://github.com/seanmccu/kitroll/blob/main/docs/settings-repo.md) | the files in your settings repo, and what you can write in `kitroll.toml` |
| [several-macs.md](https://github.com/seanmccu/kitroll/blob/main/docs/several-macs.md) | how to use kitroll with several Macs, with an example |
| [design.md](https://github.com/seanmccu/kitroll/blob/main/docs/design.md) | the design, and why |
| [CHANGELOG.md](https://github.com/seanmccu/kitroll/blob/main/CHANGELOG.md) | what changed in each release |
| [CONTRIBUTING.md](https://github.com/seanmccu/kitroll/blob/main/CONTRIBUTING.md) | how to work on kitroll |
| [SECURITY.md](https://github.com/seanmccu/kitroll/blob/main/SECURITY.md) | how to report a vulnerability |

## License

[MIT](https://github.com/seanmccu/kitroll/blob/main/LICENSE)
