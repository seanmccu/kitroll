# kitroll

**Save how your Mac is set up, and set up another one from it.**

A new Mac takes hours to set up: the apps, the settings in every pane, each app's own settings, the config files.
kitroll saves all of that in a private git repo of your own, and sets up another Mac from it. In a test with 9 apps, a
clean Mac took about 6 minutes, not counting the time it waited for answers.

- **Apps and command-line tools,** installed again by Homebrew.
- **macOS settings,** such as the Dock and its apps, Finder, keyboard shortcuts and the trackpad, without picking them
  one by one. Terminal's profiles too.
- **App settings,** for any app that keeps them where macOS expects them or that can export them itself.
- **Config files** you name, such as `.zprofile` and `.gitconfig`.
- **A checklist** for what only you can do, such as privacy permissions and signing in.

**Every Mac is separate.** Each has its own complete folder in the repo, and takes something from another Mac only when
you choose it.

**Nothing runs by itself.** You start each save and each apply, and both show what would change and ask first.

**What it needs:** a Mac with Apple silicon, and macOS 26 or newer.

**What it's not for:** Windows and Linux, documents and photos, and passwords, licenses or any other secret.

[Getting started](#getting-started) · [Commands](#commands) · [What it doesn't save](#what-it-doesnt-save) ·
[Docs](#docs)

## Getting started

You make one private git repo for your settings. Then you add your first Mac to it, and set up others from it.

### Your first Mac

1. **Make a private git repo,** empty, such as `my-macs` on GitHub. kitroll refuses one that anyone can read.
2. **Install kitroll and what it needs,** with one command in Terminal:

   ```
   /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/seanmccu/kitroll/main/setup.sh)"
   ```

   That is [Homebrew](https://brew.sh) with git, `gh`, `mas`, `uv`, and
   [gitleaks](https://github.com/gitleaks/gitleaks), which looks for secrets before every save. What is there already
   stays as it is. If it ends with a line to run first, run that.
3. **Sign git in to where your repo is.** For GitHub, `gh auth login --git-protocol https --web` does it.
4. **Add this Mac to the repo:**

   ```
   kitroll add https://github.com/you/my-macs.git
   ```

   It asks what this Mac is called, and opens a list of what is on it in your editor. Delete the lines of what it
   shouldn't save. After a yes, the rest goes to a folder for this Mac in the repo.
5. **Name the config files you want to keep** in `~/.kitroll/repo/machines/<name>/kitroll.toml`, such as
   `files = [".zprofile", ".gitconfig"]`, and run `kitroll save`.

### A new Mac, or one that was wiped

One command in Terminal restores the Mac that your settings repo calls `desktop`:

```
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/seanmccu/kitroll/main/setup.sh)" setup https://github.com/you/my-macs.git --name desktop
```

It installs the same as on your first Mac, signs in to GitHub if your repo is there, and runs `kitroll restore`. That
lists what the Mac called `desktop` has, and brings it to this one after a yes. Then it goes through what is left to
you. If it stops, run it again: it goes on from there.
[docs/new-mac.md](https://github.com/seanmccu/kitroll/blob/main/docs/new-mac.md) says what each step does, and what
differs over SSH.

### One more Mac beside the first

Set it up as your first Mac, with a name of its own, and take over from the other one what you choose, with
`kitroll compare`. [docs/several-macs.md](https://github.com/seanmccu/kitroll/blob/main/docs/several-macs.md) has an
example.

## Commands

Once a Mac is set up:

| Command | What it does |
|---|---|
| `kitroll status` | shows what differs, what waits for an apply and what isn't saved |
| `kitroll save` | saves what changed on this Mac to the repo |
| `kitroll apply` | changes this Mac to what the repo has |
| `kitroll compare` | shows what differs from another Mac in the repo, and takes over what you choose |
| `kitroll checklist` | goes through what only you can do, such as apps to download, to close or to allow something, and opens the right place for each step |

`save` and `apply` list what they would change, and ask first. What an apply replaces is kept in `~/.kitroll/backup`.
[docs/cli.md](https://github.com/seanmccu/kitroll/blob/main/docs/cli.md) has every command and option.

**Update kitroll** with `uv tool upgrade kitroll`, on every Mac.

**Apps aren't pinned.** An apply installs the newest version of what is missing. It uninstalls nothing, and leaves the
apps that are there as they are.

**Close your apps before a save or an apply.** Some store a change only as they quit. And kitroll never quits an app: it
names the ones that run, and their settings wait until you have closed them.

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
