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
  files/
windows/               every Windows PC
  winget.txt           apps (winget)
  settings.conf        settings (registry values under HKCU)
  files/
machines/<name>/       one machine, only where it differs
  machine.conf         which system it runs
  Brewfile or winget.txt
  other-apps.txt       apps installed by hand, which kitroll can't install
  settings.conf
  files/
kitroll.conf           marks the folder as a settings repo
```

**capture** records, on a new branch, then opens a pull request:

- **Apps.** Everything installed, less what the shared list already has, into the machine's
  `Brewfile` or `winget.txt`. Apps installed by hand go into `other-apps.txt`.
- **Settings.** The current value of each setting in a `settings.conf`, in the file it's in.
  Capture doesn't discover new settings: you choose them with `kitroll track`.
- **Files.** The current copy of each tracked file, in the layer it's in.

Capture never moves anything between layers and never deletes from a shared one. Something new
lands in the machine's folder: when every machine should have it, move it up in the pull request.
The pull request lists what needs a look, such as a shared app this machine doesn't have.

**apply** installs missing apps (never upgrading or removing any), writes the settings that
differ, and copies the files that differ into the home folder, keeping each file it replaces in
`~/.kitroll-backup/`. `--dry-run` shows what it would change. It's safe to run again.

## Install

**Mac**: needs Homebrew, then `brew install gh gitleaks mas` (git and jq come with macOS).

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

A file in your home folder:

```
kitroll track file ~/.config/linearmouse/linearmouse.json --to macos
```

A setting: run `kitroll watch-settings`, change the setting in System Settings while it watches,
press Return, and it prints the `kitroll track` line for each key that changed:

```
kitroll track setting com.apple.dock autohide --to macos
```

`--to machine` (the default) is this machine only, `--to macos` every Mac, `--to shared` every
machine (files only). On Windows, add files under `files/` and registry values to
`settings.conf` by hand.

A setting is a `bool`, `int`, `float` or `string` (on Windows, a `dword`, `qword`, `string` or
`expandstring` under HKCU). Lists and dictionaries, such as the apps in the Dock, aren't tracked.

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
tests/smoke.sh      # runs every macOS command on a throwaway repo and home folder
```
