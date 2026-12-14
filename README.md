# kitroll

Keep how your machines are set up (apps, settings and config files) in a git repo, for each Mac
and Windows PC you use. One command records a machine into a pull request; another sets a machine
up from the repo.

```
kitroll capture     # record this machine: opens a pull request against your settings repo
kitroll apply       # set this machine up from your settings repo
```

kitroll is the tool. Your machines live in a separate **settings repo**, which you keep private.

> Windows support is written but not yet tested on a real PC.

## How it works

A settings repo has layers, from least to most specific. The most specific wins:

```
shared/files/          files for every machine, laid out as in the home folder
macos/                 every Mac
  Brewfile             apps (Homebrew and the App Store)
  settings.conf        settings (`defaults` keys)
  settings/            the values of settings that are lists or dictionaries
  dock.txt             the apps in the Dock, if you track them
  files/
windows/               every Windows PC
  winget.txt           apps (winget)
  settings.conf        settings (registry values under HKCU)
  files/
machines/<name>/       one machine, only where it differs
  machine.conf         which system it runs
  Brewfile or winget.txt
  other-apps.txt       apps installed by hand, which kitroll can't install
  safari-extensions.txt  Safari extensions, and which are turned on
  settings.conf
  files/
kitroll.conf           marks the folder as a settings repo
```

**capture** records, on a new branch, then opens a pull request:

- **Apps.** Everything installed, less what the shared list already has, into the machine's
  `Brewfile` or `winget.txt`. Apps installed by hand go into `other-apps.txt`, and on a Mac,
  Safari extensions into `safari-extensions.txt`.
- **Settings.** The current value of each setting in a `settings.conf`, in the file it's in.
  Capture doesn't discover new settings: you choose them with `kitroll track`, and
  `kitroll suggest` lists candidates.
- **Files.** The current copy of each tracked file, in the layer it's in.

Capture never moves anything between layers and never deletes from a shared one. Something new
lands in the machine's folder: when every machine should have it, move it up in the pull request.
The pull request lists what needs a look, such as a shared app this machine doesn't have.

**apply** installs missing apps (never upgrading or removing any), writes the settings that
differ, and copies the files that differ into the home folder, keeping each file it replaces in
`~/.kitroll-backup/`. It ends the apps part with the Safari extensions to turn on: Safari lets
only you do that. `--dry-run` shows what it would change. It's safe to run again.

## Install

**Mac**: needs the command line tools (`xcode-select --install`, for git and python3) and
Homebrew, then `brew install gh gitleaks mas`. jq comes with macOS.

```
git clone https://github.com/seanmccu/kitroll ~/git/kitroll
ln -s ~/git/kitroll/bin/kitroll "$(brew --prefix)/bin/kitroll"
```

**Windows**: needs winget, then `winget install --id Git.Git -e`, `GitHub.cli` and
`Gitleaks.Gitleaks` the same way. Clone kitroll, then add to your PowerShell profile:

```
function kitroll { & "$HOME\git\kitroll\bin\kitroll.ps1" @args }
```

Windows runs only signed scripts by default. To run kitroll, either allow local scripts for your
account (`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`) or call it with
`powershell -ExecutionPolicy Bypass -File ...\bin\kitroll.ps1`.

## Start a settings repo

```
kitroll init ~/git/my-machines
cd ~/git/my-machines
git add -A && git commit -m "Start a kitroll settings repo"
gh repo create my-machines --private --source . --push
kitroll capture
```

The first capture asks for the machine's folder name (`mac-mini`, `work-laptop`) and remembers it
in `.machine`, which git ignores.

## Choose what to track

Start with `kitroll suggest`. It looks over the Mac and prints a command for each thing that may
be worth tracking and isn't yet. It changes nothing:

```
kitroll suggest
```

```
# Settings that differ from macOS's defaults
kitroll track setting NSGlobalDomain com.apple.swipescrolldirection      # Natural scrolling (now false; default true)
kitroll track setting com.apple.finder ShowPathbar                       # Show the path bar (now true; default false)

# AutoRaise (com.sbmpost.AutoRaise)
kitroll track setting com.sbmpost.AutoRaise autoRaiseDelay               # 0

# Apps installed by hand that Homebrew could manage. ...
brew install --cask --adopt signal                                       # Signal.app

# Config files in your home folder. ...
kitroll track file ~/.gitconfig                                          # 12 lines
```

What it checks:

- **macOS settings**, from a list of common ones and their defaults in
  [`lib/macos-defaults.conf`](lib/macos-defaults.conf). macOS has no list of its own defaults to
  compare against, so this one is written by hand. Where the default isn't known, a setting is
  listed whenever it's set, marked `default not known`. If you find a wrong default or a setting
  worth adding, fix it there.
- **Apps' own settings**, for each app in `/Applications` not from Apple. It leaves out keys that
  are the app's own state (window positions, update checks, first-run flags) and any whose name
  suggests a secret or personal detail (a license, an account, a token), and shows only the
  values of numbers and switches. An app with more than 15 settings is summed up in a line:
  its own export or sync usually serves better.
- **Apps installed by hand** that a Homebrew cask installs under the same name.
- **Config files**: well-known ones such as `~/.zshrc` and `~/.gitconfig`, and files named like
  config in `~/.config` and in the home folder's other hidden folders. It skips names that look
  like secrets or an app's state, binary files and anything over 64 KB.
- **The Dock**, if it isn't tracked.

What it can't decide for you:

- **Whether you meant it.** A setting that differs from its default may be one macOS changed
  itself, such as the dark appearance when Appearance is on Auto.
- **What's inside a file.** Read a config file before tracking it: a name can't show that it
  holds a password.
- **Which layer.** kitroll track puts each thing in this machine's folder. Add `--to macos` for
  what every Mac should have, and `--to shared` for files every machine should have. Settings
  tied to this Mac's hardware, such as mouse speed, are best left in its own folder.
- **Noise.** Some apps keep hundreds of settings that are their own bookkeeping, or tied to one
  Mac's displays. Track the few you changed, found with watch-settings, or use the app's export.

To track something suggest doesn't find, a file in your home folder:

```
kitroll track file ~/.config/linearmouse/linearmouse.json --to macos
```

A setting: run `kitroll watch-settings`, change the setting in System Settings while it watches,
press Return, and it prints the `kitroll track` line for each key that changed:

```
kitroll track setting com.apple.dock autohide --to macos
```

`--to machine` (the default) is this machine only, `--to macos` every Mac, `--to shared` every
machine (files only). On Windows, which `kitroll suggest` doesn't cover yet, add files under
`files/` and registry values to `settings.conf` by hand.

On a Mac, a setting can be:

- **A value**: `bool`, `int`, `float` or `string`, written in `settings.conf` as
  `autohide = bool true`.
- **A list or dictionary**, such as Finder's view options or keyboard shortcuts: `settings.conf`
  says `FK_DefaultIconViewSettings = plist`, and the value is an XML file under `settings/`.
- **Kept for each Mac separately**, such as which icons the menu bar shows. macOS keeps these
  apart (`defaults -currentHost`); track them with `--current-host`, and `settings.conf` puts
  them under `[currentHost DOMAIN]`.
- **The apps in the Dock**: `kitroll track dock` keeps them in `dock.txt`, a path a line, so a
  Dock can be set up on a Mac where the apps sit in the same places. The Dock's own setting holds
  data that only works on the Mac it came from.

On Windows, a setting is a `dword`, `qword`, `string` or `expandstring` under HKCU.

### Protected apps, such as Safari

macOS keeps the settings of sandboxed apps such as Safari, Mail and Notes where other apps can't
read them. kitroll can track them only if the app you run it in (Terminal, iTerm, your editor)
has **Full Disk Access**, in System Settings > Privacy & Security. Weigh that first: anything you
run in that app can then read your mail, messages and other apps' data. Without it, kitroll says
which settings it skipped and why, and `watch-settings` doesn't watch those apps.

Safari extensions are listed either way, from the apps that provide them. Whether each one is
turned on is in Safari's protected folder, so without Full Disk Access the list marks them `?`.
Safari lets only you turn an extension on, so `apply` prints a list to do by hand. If you turn on
"Share across devices" in Safari's Extensions settings, iCloud keeps your Macs in step instead.

### What kitroll can't capture

- Privacy permissions (camera, microphone, screen recording, Accessibility), login items,
  FileVault, Touch ID and your Apple Account: macOS lets only you, or a device management
  server, change them.
- Finder's sidebar and a folder's own view settings (kept in that folder's hidden `.DS_Store`).
- Settings an app keeps somewhere other than `defaults`, such as in its own database.
- Safari's bookmarks, tabs, history and profiles: iCloud already syncs them.

## Secrets

A settings repo must never hold a secret, even a private one:

- kitroll refuses to copy files that may hold one: SSH and GPG keys, cloud credentials, `gh`'s
  `hosts.yml` (it holds your GitHub token), `.env` files, anything with `token`, `secret`,
  `password` or `credential` in its name. The list is `DENY_PATTERNS` in `lib/common.sh` and
  `lib/common.ps1`.
- capture runs gitleaks on each commit and stops if it finds anything.
- You track files one by one, never a whole folder.

If a secret does get committed, rotate it: deleting it from the repo doesn't remove it from the
history.

Keep the settings repo private for another reason too: `kitroll apply` installs what it lists, so
whoever can change it decides what runs on your machines.

## Developing

```
shellcheck bin/kitroll lib/*.sh tests/*.sh
tests/smoke.sh      # runs every macOS command on a throwaway repo, home folder and settings domain
```
