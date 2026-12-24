# kitroll

**Save how your Mac is set up, and set up another one from it.**

> **kitroll is being rebuilt and can't be used yet.** Nothing has been released. This page says what it will be. The
> plan and its order are in [0.1.0: set up a clean Mac in 20 minutes](https://github.com/seanmccu/kitroll/issues/9).

A new Mac takes hours to set up: the apps, the settings in every pane, each app's own settings, the config files.
kitroll will save all of that in a private git repo of your own, and set up another Mac from it. The goal for 0.1.0 is a
clean Mac in 20 minutes, not counting large downloads.

- **Apps and command-line tools,** installed again by Homebrew.
- **macOS settings,** such as the Dock, Finder, keyboard and trackpad, without picking them one by one.
- **App settings,** for any app that keeps them where macOS expects them, and Safari's.
- **Config files** you name, such as `.zprofile` and `.gitconfig`.
- **A checklist** for what only you can do, such as privacy permissions and signing in.

**Every Mac is separate.** Each has its own complete folder in the repo, and takes something from another Mac only when
you choose it.

**Nothing runs by itself.** You start each save and each apply, and both show what would change and ask first.

**What it's not for:** Windows and Linux, documents and photos, and passwords, licenses or any other secret.

## Commands

So far, `kitroll init` and `kitroll save` save the config files you name, and `kitroll config` shows kitroll's own
settings and where each came from. They are in
[docs/cli.md](https://github.com/seanmccu/kitroll/blob/main/docs/cli.md), with the options, output, exit codes and log
that every command has.

## Docs

| Page | What it's for |
|---|---|
| [cli.md](https://github.com/seanmccu/kitroll/blob/main/docs/cli.md) | the command-line interface |
| [settings-repo.md](https://github.com/seanmccu/kitroll/blob/main/docs/settings-repo.md) | the files in your settings repo, and what you can write in `kitroll.toml` |
| [design.md](https://github.com/seanmccu/kitroll/blob/main/docs/design.md) | the design, and why |
| [CHANGELOG.md](https://github.com/seanmccu/kitroll/blob/main/CHANGELOG.md) | what changed in each release |
| [CONTRIBUTING.md](https://github.com/seanmccu/kitroll/blob/main/CONTRIBUTING.md) | how to work on kitroll |
| [SECURITY.md](https://github.com/seanmccu/kitroll/blob/main/SECURITY.md) | how to report a vulnerability |

## License

[MIT](https://github.com/seanmccu/kitroll/blob/main/LICENSE)
