# Security

kitroll saves a Mac's apps, settings and config files to a private git repo of your own, and sets up another Mac from
it. [docs/design.md](docs/design.md) has the design.

## Reporting a vulnerability

Report it privately: on this repo's Security tab, choose "Report a vulnerability". Please don't open a public issue or
pull request for it.

Worth reporting, for example:

- A private value in a log, or in the settings repo although kitroll says that it leaves it out.
- A save that goes to a repo that a stranger can read, or one that skips the scan for secrets.
- Something in the settings repo that makes kitroll run a command that nobody approved on that Mac, or write outside the
  files, settings and apps that it lists.

A vulnerability in macOS, Homebrew, git, gitleaks or an app belongs with that project.

These limits are known, and aren't vulnerabilities on their own:

- **gitleaks doesn't find every secret.**
  [What gitleaks skips](docs/settings-repo.md#what-gitleaks-skips) has what it doesn't look at.
- **Who can read the settings repo** can read all that is saved. kitroll doesn't encrypt it. It only checks that a
  stranger can't read it.
- **Who can change the settings repo** can have your Macs install an app or a tap that does harm. An apply lists what it
  installs before it asks. [docs/design.md](docs/design.md#a-command-is-shown-before-it-runs) says what kitroll checks.
- **`~/.kitroll/backup` can hold private values.** It stays on the Mac, in a folder that only you can read.

## Supported versions

Only the latest release gets fixes. `uv tool upgrade kitroll` installs it.
