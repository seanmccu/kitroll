# The settings repo

The private git repo of your own that kitroll saves your Macs to. This page says what each file in it is, and what you
can write in `kitroll.toml`. A change to either changes this file in the same pull request.

## Layout

```
.gitleaksignore           harmless text that gitleaks takes for a secret, if there is any
machines/
  desktop/                one Mac, complete
    kitroll.toml          what you decide by hand
    Brewfile              apps and command-line tools
    settings.toml         macOS and app settings
    checklist.toml        what is left to a person on a new Mac
    data/                 values that don't fit on a line, and what apps export
    files/                config files, laid out as in the home folder
  laptop/                 another Mac, just as complete
    ...
```

Each Mac has a folder of its own, by the name it has in kitroll's settings (`machine.name`), and shares nothing with
another. On a Mac, the repo is in `~/.kitroll/repo`.

**You edit `kitroll.toml` and, if you need it, `.gitleaksignore`. kitroll writes everything else.** To change one of
those files, change the Mac and save it: a save makes the folder match the Mac.

| In a Mac's folder | What it is | Written by | Comes with |
|---|---|---|---|
| `kitroll.toml` | what to save of this Mac beyond what kitroll finds, and what not to | you. kitroll makes it, with every key explained and empty | [#13](https://github.com/seanmccu/kitroll/issues/13) |
| `files/` | the config files under `files` in `kitroll.toml` | kitroll | [#13](https://github.com/seanmccu/kitroll/issues/13) |
| `Brewfile` | apps and command-line tools, in Homebrew's own format | kitroll | [#14](https://github.com/seanmccu/kitroll/issues/14) |
| `settings.toml` | the settings that an apply sets | kitroll | [#6](https://github.com/seanmccu/kitroll/issues/6) |
| `data/` | a property list, as XML, for each value that is nested or binary, and what apps export | kitroll | [#6](https://github.com/seanmccu/kitroll/issues/6), [#15](https://github.com/seanmccu/kitroll/issues/15) |
| `checklist.toml` | what an apply can't do and a person has to | kitroll | [#14](https://github.com/seanmccu/kitroll/issues/14), [#6](https://github.com/seanmccu/kitroll/issues/6) |

**`data/` comes later,** with the issues in the last column. Until then, no folder has it.

## Working in the repo by hand

The clone in `~/.kitroll/repo` is a normal git repo, and you can also edit on GitHub. kitroll only ever changes this
Mac's folder in it, and only uses the branch `main`.

| You change | kitroll |
|---|---|
| this Mac's `kitroll.toml`, here or on GitHub | keeps it, and the next save commits it if you didn't |
| it both here and on GitHub | stops. Put what you want to keep in the one here, and undo the change on GitHub |
| another file in this Mac's folder | puts it back at the next save or apply |
| anything else, such as a README, `.gitleaksignore` or another Mac's folder | stops until you commit and push it, or undo it |

- **Your git settings only count for reaching the repo,** such as how you sign in. Hooks, signing, line endings and
  ignored files don't, also not those in a `.gitignore` or `.gitattributes` in the repo.
- **Each commit of kitroll's is by the Mac,** with its name and the address `kitroll@localhost`.
- **What you commit yourself isn't scanned for secrets.** kitroll scans what it commits.

## `kitroll.toml`

It can stay as kitroll made it: every key is optional. Edit it in `~/.kitroll/repo/machines/<name>/`, and the next save
commits it with the rest.

```toml
# Config files to keep, as paths in the home folder
files = [".zprofile", ".gitconfig", "Library/Application Support/Code/User/settings.json"]

# Never saved or applied
skip = ["setting com.apple.dock tilesize", "cask docker-desktop"]

# Your own steps, at the end of the checklist
steps = ["Enter the license from the password manager", "Clone your repos"]

# An app that needs help, by its identifier
[app."com.example.viewer"]
download = "https://example.com/download"

[app."com.example.editor"]
save = '''editor --export "$KITROLL_FILE"'''
apply = '''editor --import "$KITROLL_FILE"'''
```

| Key | What it is | Comes with |
|---|---|---|
| `files` | config files to keep, as paths in the home folder | [#13](https://github.com/seanmccu/kitroll/issues/13) |
| `skip` | what is never saved or applied, by the names that `kitroll status` shows. What is saved already is taken out at the next save | [#13](https://github.com/seanmccu/kitroll/issues/13) |
| `steps` | your own steps, at the end of the checklist | [#17](https://github.com/seanmccu/kitroll/issues/17) |
| `download` | for an app that Homebrew doesn't have: the page to get it from | [#14](https://github.com/seanmccu/kitroll/issues/14) |
| `save`, `apply` | for an app that exports and imports its settings itself: the two commands that do it. `save` writes the file that `$KITROLL_FILE` names, and `apply` reads it | [#15](https://github.com/seanmccu/kitroll/issues/15) |

- **kitroll already checks all of them,** but `steps`, `save` and `apply` do nothing until their issue is done.
- **A name under `files` that kitroll doesn't take is an error:** see [config files](#config-files).
- **The first three are lists of texts,** and have to be above the first app. In TOML, what comes after a line such as
  `[app."com.example.viewer"]` belongs to that app.
- **`download`, `save` and `apply` go under `[app."<identifier>"]`,** with the quotes. This prints an app's identifier:
  `osascript -e 'id of app "Viewer"'`.
- **A command goes between `'''`,** where quotes and backslashes stay as they are.
- **Never write a secret in it,** such as a license or a password. It is committed like the other files.

These are errors, and all of them are shown at once, by the name of the key and without its value:

- a key that kitroll doesn't know;
- a value of the wrong type;
- `save` without `apply`, or the other way round. Empty text counts as not there.

## Config files

The files under `files` in `kitroll.toml` are copied as they are, to `files/` and back. So is whether a file can be run.
A file that is a link is saved as what it links to, and an apply changes that and leaves the link.

kitroll doesn't take these. They are errors that say why:

| Name | Why |
|---|---|
| anything in `.ssh`, `.gnupg`, `.aws`, `.azure`, `.kube` or `.config/1Password` | it may hold a secret |
| `.netrc`, `.npmrc`, `.pypirc`, `.git-credentials`, `.docker/config.json`, `.config/gh/hosts.yml`, `.claude.json`, `.parsec/user.bin` | it may hold a secret |
| a key or certificate, such as `*.pem`, `*.key` or `*id_ed25519*`, an `.env` file, and a name with `secret`, `token`, `credential` or `password` in it | it may hold a secret |
| `CLAUDE.md`, rules, skills and project memories in `.claude` | [memloft](https://github.com/seanmccu/memloft) syncs them, and two tools can't both write one file. Claude Code's `settings.json` can be listed |
| anything in `.kitroll` | each Mac has its own |
| a folder | list the files in it that you want to keep |

A name can't tell what is in a file, so gitleaks scans what is in it too. Neither finds everything: read a file before
you list it.

## The files kitroll writes

`Brewfile` is Homebrew's own format, so `brew bundle` can use it without kitroll. [apps.md](apps.md) says what is in it.

```ruby
brew "gh"
cask "docker-desktop"
mas "CotEditor", id: 1024640650
```

`settings.toml` and `checklist.toml` are sorted, with one item on a line, so that a change reads well in git. In
`settings.toml`, a comment after an item says what it is.

```toml
# settings.toml
["com.apple.dock"]
autohide = true  # hide the Dock automatically
tilesize = 45.0  # Dock size

["com.apple.screencapture"]
location = "~/Pictures/Screenshots"  # the folder for screenshots. Without it, they go to the desktop

["currentHost com.apple.screensaver"]
idleTime = 300  # seconds until the screen saver starts: 0 is never
```

A table is a domain, as macOS calls the settings that belong together. [macos-settings.md](macos-settings.md) says what
is saved, and has every setting.

```toml
# checklist.toml
[download]
"com.example.viewer" = "Viewer"

[system]
computer_name = "Desk"
filevault = true
power_ac_sleep = 0
remote_login = true
```

### Settings that need an administrator

`[system]` in `checklist.toml` has the macOS settings that only an administrator can change. kitroll reads them, which
needs no password, and never sets them. Where a Mac differs, `kitroll apply` lists each with what you have to do. In
`skip`, its name has `system` in front, such as `system remote_login`.

| Name | What it is | Where to set it |
|---|---|---|
| `computer_name` | the Mac's name | General > About |
| `filevault` | whether FileVault encrypts the disk | Privacy & Security |
| `firewall` | whether the firewall is on | Network > Firewall |
| `firewall_block_all` | whether it blocks all incoming connections | Network > Firewall > Options |
| `remote_login` | whether the Mac can be reached with SSH | General > Sharing |
| `screen_sharing` | whether its screen can be shared | General > Sharing |
| `power_<source>_<setting>` | a power setting, for each source of power that the Mac knows: `ac` is the power adapter, `battery` the battery, and `ups` a UPS | `sudo pmset` with `-c`, `-b` or `-u`, the setting and the value |

The power settings have the names and values of `pmset`: `man pmset` explains them. Most of them are also in System
Settings, under Energy or Battery and under Lock Screen, but not always with the same choices.

| Power setting | What it is |
|---|---|
| `sleep`, `displaysleep`, `disksleep` | the minutes until the Mac, the display and hard disks sleep. 0 is never |
| `womp` | wake for network access. 1 is on, as for the ones below but `powermode` |
| `powernap` | Power Nap |
| `autorestart`, `autorestartatconnect` | start up after a power failure, and when power is connected |
| `lowpowermode`, `highpowermode`, `powermode` | the energy mode. A Mac has only those that its model knows. For `powermode`, 0 is automatic, 1 low power and 2 high power |
| `lessbright` | dim the display a little |

- **`pmset` has more,** such as `hibernatemode` and `standby`. They aren't saved: System Settings doesn't show them, and
  what is right depends on the model of the Mac.
- **A setting that a Mac can't have,** such as one for the battery on a desktop, waits until you add it to `skip`.

## When gitleaks takes something harmless for a secret

Every save is scanned with [gitleaks](https://github.com/gitleaks/gitleaks), and one with a secret in it stops before
anything is committed. If it is a real secret, take it out of the file, or the file out of `files`.

If it is harmless, add the finding's line from the error, its fingerprint, to `.gitleaksignore` at the top of the
settings repo. Make the file if there is none, commit and push it, and save again:

```
# An example token from the manual
machines/desktop/files/.zprofile:generic-api-key:12
```

A fingerprint is the file's path from the top of the repo, the name of gitleaks' rule, and the line. If the text moves
to another line, gitleaks can report it again. Then change the number.
