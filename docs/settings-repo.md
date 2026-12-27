# The settings repo

The private git repo of your own that kitroll saves your Macs to. This page says what each file in it is, and what you
can write in `kitroll.toml`. A change to either changes this file in the same pull request, and [cli.md](cli.md) says
which changes are breaking ones.

## Layout

```
.gitleaksignore           harmless text that gitleaks takes for a secret, if there is any
machines/
  desktop/                one Mac, complete
    kitroll.toml          what you decide by hand
    Brewfile              apps and command-line tools
    settings.toml         macOS and app settings
    checklist.toml        what is left to a person on a new Mac
    data/                 settings that don't fit on a line, and what apps export
    files/                config files, laid out as in the home folder
  laptop/                 another Mac, just as complete
    ...
```

Each Mac has a folder of its own, by the name it has in kitroll's settings (`machine.name`), and shares nothing with
another. On a Mac, the repo is in `~/.kitroll/repo`. [several-macs.md](several-macs.md) has an example with two Macs,
and how to remove one.

**You edit `kitroll.toml` and, if you need it, `.gitleaksignore`. kitroll writes everything else.** To change one of
those files, change the Mac and save it: a save makes the folder match the Mac.

| In a Mac's folder | What it is | Written by | Comes with |
|---|---|---|---|
| `kitroll.toml` | what to save of this Mac beyond what kitroll finds, and what not to | you. `kitroll add-mac` makes it, with every key explained, and what you left out under `skip` | [#13](https://github.com/seanmccu/kitroll/issues/13) |
| `files/` | the config files under `files` in `kitroll.toml` | kitroll | [#13](https://github.com/seanmccu/kitroll/issues/13) |
| `Brewfile` | apps and command-line tools, in Homebrew's own format | kitroll | [#14](https://github.com/seanmccu/kitroll/issues/14) |
| `settings.toml` | the settings that an apply sets | kitroll | [#6](https://github.com/seanmccu/kitroll/issues/6), [#15](https://github.com/seanmccu/kitroll/issues/15) |
| `data/` | property lists, as XML, with the settings that don't fit on a line in `settings.toml`, and what apps export | kitroll | [#6](https://github.com/seanmccu/kitroll/issues/6), [#15](https://github.com/seanmccu/kitroll/issues/15) |
| `checklist.toml` | what an apply can't do and a person has to: the steps of [`kitroll checklist`](checklist.md) | kitroll | [#14](https://github.com/seanmccu/kitroll/issues/14), [#6](https://github.com/seanmccu/kitroll/issues/6), [#17](https://github.com/seanmccu/kitroll/issues/17) |

## Working in the repo by hand

The clone in `~/.kitroll/repo` is a normal git repo, and you can also edit on GitHub. kitroll only ever changes this
Mac's folder in it, and only uses the branch `main`.

| You change | kitroll |
|---|---|
| this Mac's `kitroll.toml`, here or on GitHub | keeps it, and the next save commits it if you didn't |
| it both here and on GitHub | stops. Put what you want to keep in the one here, and undo the change on GitHub |
| another file in this Mac's folder | puts it back at the next save, apply or compare |
| anything else, such as a README, `.gitleaksignore` or another Mac's folder | stops until you commit and push it, or undo it |
| a folder in this Mac's folder into a link, such as `files/` | stops until you remove the link and commit and push that. A save would write where it leads, such as to another Mac's folder |

- **Your git settings only count for reaching the repo,** such as how you sign in. Hooks, signing, line endings and
  ignored files don't, also not those in a `.gitignore` or `.gitattributes` in the repo. A config for gitleaks that you
  have in `GITLEAKS_CONFIG` or `GITLEAKS_CONFIG_TOML` doesn't count either.
- **Each commit of kitroll's is by the Mac,** with its name and the address `kitroll@localhost`.
- **What you commit yourself isn't scanned for secrets.** kitroll scans what it commits.

## `kitroll.toml`

It can stay as `kitroll add-mac` made it, with what you [deleted from its list](cli.md#the-list-in-your-editor) under
`skip`: every key is optional. Edit it in `~/.kitroll/repo/machines/<name>/`, and the next
save commits it with the rest.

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
| `steps` | your own steps, at the end of [the checklist](checklist.md#your-own-steps) | [#17](https://github.com/seanmccu/kitroll/issues/17) |
| `download` | for an app that Homebrew doesn't have: the page to get it from. [The checklist](checklist.md#what-it-opens) opens it, if it is a web page | [#14](https://github.com/seanmccu/kitroll/issues/14) |
| `save`, `apply` | for an app that exports and imports its settings itself: the two commands that do it. `save` writes the file that `$KITROLL_FILE` names, and `apply` reads it. [app-settings.md](app-settings.md#a-pair-of-commands) has an example, and says how they run | [#15](https://github.com/seanmccu/kitroll/issues/15) |

- **A command runs only after you have seen it on the Mac it runs on, and approved it.** A change to it needs a new
  approval: [app-settings.md](app-settings.md#before-a-command-runs-for-the-first-time).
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
- `save` without `apply`, or the other way round. Empty text counts as not there;
- `save` and `apply` for one of Apple's apps, or for a name that no identifier has, such as one with a `/` in it.

## Config files

The files under `files` in `kitroll.toml` are copied as they are, to `files/` and back. So is whether a file can be run.
A file that is a link is saved as what it links to, and an apply changes that and leaves the link.

**A file in `files/` that isn't under `files` any more is never written to the Mac.** The next save takes it out of the
folder. Until then, it is a step of [the checklist](checklist.md), in case you want to list it again.

kitroll doesn't take these. They are errors that say why:

| Name | Why |
|---|---|
| anything in `.ssh`, `.gnupg`, `.aws`, `.azure`, `.kube`, `.config/1Password`, `.config/op`, `.config/gcloud`, `Library/Keychains` or `Library/Cookies` | it may hold a secret |
| `.netrc`, `.npmrc`, `.pypirc`, `.pgpass`, `.my.cnf`, `.curlrc`, `.wgetrc`, `.terraformrc`, `.git-credentials`, `.docker/config.json`, `.config/gh/hosts.yml`, glab's `config.yml`, `rclone.conf`, `.m2/settings.xml`, `.gradle/gradle.properties`, `.claude.json`, `.parsec/user.bin` | it may hold a secret |
| the history of a shell, such as `.zsh_history` | it may hold a secret |
| a key or certificate, such as `*.pem`, `*.key` or `*id_ed25519*`, an `.env` or `.envrc` file, and a name with `secret`, `token`, `credential` or `password` in it | it may hold a secret |
| `CLAUDE.md`, rules, skills and project memories in `.claude` | [memloft](https://github.com/seanmccu/memloft) syncs them, and two tools can't both write one file. Claude Code's `settings.json` can be listed |
| anything in `.kitroll` | each Mac has its own |
| a folder | list the files in it that you want to keep |
| a link to any of these, or into the clone of the settings repo | what holds for where it leads. A save or an apply puts back what is in the clone, and would undo what you changed through the link. Put a copy of the file there in its place |

A name can't tell what is in a file, so gitleaks scans what is in it too. Neither finds everything, and
[gitleaks skips some files and lines](#what-gitleaks-skips): read a file before you list it.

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

["com.example.viewer"]
"recent folders" = ["~/Pictures"]
zoom = 1.5

["currentHost com.apple.screensaver"]
idleTime = 300  # seconds until the screen saver starts: 0 is never
```

A table is a domain, as macOS calls the settings that belong together. Its name says whose they are:

| Table | Whose settings |
|---|---|
| `NSGlobalDomain`, a name that starts with `com.apple.`, and either with `currentHost` in front | macOS's and those of Apple's apps. [macos-settings.md](macos-settings.md) says what is saved, and has every setting |
| any other name, such as `com.example.viewer` | those of the app with this identifier, by the names that the app gives them. They have no comment, since only the app knows what they are. [app-settings.md](app-settings.md) says what is saved |

`data/` has what doesn't fit on a line, as property lists, and what apps export. A file with nothing left in it goes.

- **For macOS,** it has a file for each
  [setting that holds several things](macos-settings.md#settings-that-hold-several-things), in a folder for its domain.
  The files have the names that kitroll's list has, whatever you call a profile.
- **For any other app,** it has one file with all of its settings that aren't text, a number, true or false, or a list
  of those. The file has the app's identifier as its name, and the settings are in it by their names.
- **For an app with [a pair of commands](app-settings.md#a-pair-of-commands),** it has what the app exported, as the app
  wrote it: the file `export`, in a folder with the app's identifier as its name. kitroll refuses one that is a link.

| File in `data/` | What is in it |
|---|---|
| `com.apple.symbolichotkeys/AppleSymbolicHotKeys.plist` | macOS's keyboard shortcuts, by Apple's number for each |
| `NSGlobalDomain/NSUserKeyEquivalents.plist` | keyboard shortcuts for menu items, by their titles |
| `com.apple.Terminal/Window Settings.plist` | Terminal's profiles, by their names |
| `com.apple.HIToolbox/AppleEnabledInputSources.plist` | input sources, by the names that macOS has for them |
| `currentHost NSGlobalDomain/com.apple.keyboard.modifiermapping.<numbers>.plist` | modifier keys of a keyboard, by Apple's number for each |
| `com.example.viewer.plist` | what of the settings of the app `com.example.viewer` isn't in `settings.toml` |
| `com.example.editor/export` | what the app `com.example.editor` exported |

```toml
# checklist.toml
[accessibility]
"com.example.editor" = "Editor"
"com.example.viewer" = "Viewer"

[download]
"com.example.viewer" = "Viewer"

[network_extension]
"com.example.tunnel.network" = "Tunnel"

[system]
power_ac_sleep = 0
remote_login = true
```

### Settings that need an administrator

`[system]` in `checklist.toml` has the macOS settings that only an administrator can change. kitroll reads them, which
needs no password, and never sets them. Where a Mac differs, each is a step of [`kitroll checklist`](checklist.md), which
says what to set and opens the right place for it. In `skip`, its name has `system` in front, such as
`system remote_login`.

Only what somebody chose is saved, [as for the other macOS settings](macos-settings.md#what-is-saved): a setting that is
at its default isn't in the file. The default of those that are on or off is off.

| Name | What it is | Where to set it |
|---|---|---|
| `firewall` | whether the firewall is on | Network > Firewall |
| `firewall_block_all` | whether it blocks all incoming connections | Network > Firewall > Options |
| `remote_login` | whether the Mac can be reached with SSH | General > Sharing |
| `screen_sharing` | whether its screen can be shared | General > Sharing |
| `power_<source>_<setting>` | a power setting, for each source of power that the Mac knows: `ac` is the power adapter, `battery` the battery, and `ups` a UPS | `sudo pmset` with `-c`, `-b` or `-u`, the setting and the value |

**FileVault and the Mac's name aren't saved.** macOS can turn FileVault on by itself while a Mac is set up, and it makes
a name from yours and the model. Nothing shows whether you chose either, so set them by hand on a new Mac. With
FileVault on, a Mac waits for a password after a power failure. Without a screen, enter it with SSH, which needs Remote
Login and macOS 26 or newer: `man apple_ssh_and_filevault` explains it.

The power settings have the names and values of `pmset`: `man pmset` explains them. Most of them are also in System
Settings, under Energy or Battery and under Lock Screen, but not always with the same choices.

| Power setting | What it is | Default for `ac` | For `battery` | For `ups` |
|---|---|---|---|---|
| `autorestart` | start up after a power failure: 1 is on | `0` | `0` | `0` |
| `autorestartatconnect` | start up when power is connected: 1 is on | `0` | `0` | `0` |
| `disksleep` | minutes until hard disks sleep: 0 is never | `10` | `10` | `10` |
| `displaysleep` | minutes until the display turns off: 0 is never | `10` | `2` | `2` |
| `lessbright` | dim the display a little: 1 is on | `0` | `1` | `1` |
| `lowpowermode` | Low Power Mode: 1 is on | `0` | `0` | `0` |
| `powermode` | energy mode: 0 is automatic, 1 low power, 2 high power | `0` | `0` | `0` |
| `powernap` | Power Nap: 1 is on | `1` | `1` or `0` | `0` or `1` |
| `sleep` | minutes until the Mac sleeps: 0 is never | `1` or `10` or `2147483647` | `1` or `10` or `2147483647` | `1` or `10` or `2147483647` |
| `womp` | wake for network access: 1 is on | `1` | `0` | `0` |

- **Where there is more than one default,** none of them is saved. `sleep` is `1` with Apple silicon, `10` with Intel
  and the long number in a virtual Mac. `powernap` on a battery is `0` with Intel, and for a UPS macOS can take what it
  has for a battery.
- **A Mac has only the energy mode that its model knows:** `lowpowermode`, or `powermode` in its place.
- **`pmset` has more,** such as `hibernatemode` and `standby`. They aren't saved: System Settings doesn't show them, and
  what is right depends on the model of the Mac.
- **A setting that a Mac can't have,** such as one for the battery on a desktop, waits until you add it to `skip`.

### What apps were allowed

These tables in `checklist.toml` have what somebody allowed the apps on this Mac. macOS lets only a person do that, so
kitroll reads it and never changes it. Where a Mac differs, it is a step of [`kitroll checklist`](checklist.md), one for
each table, which opens the right place in System Settings.

| Table | What it is | Where to allow it |
|---|---|---|
| `accessibility` | control this Mac | Privacy & Security > Accessibility (or Device Control and Data Access) |
| `full_disk_access` | read all files, also those of other apps | Privacy & Security > Full Disk Access |
| `input_monitoring` | see what is typed in other apps | Privacy & Security > Input Monitoring |
| `screen_recording` | record the screen and the sound | Privacy & Security > Screen & System Audio Recording |
| `camera_extension` | a system extension that is a camera | General > Login Items & Extensions > Camera Extensions |
| `driver_extension` | one that is a driver | General > Login Items & Extensions > Driver Extensions |
| `endpoint_security` | one that watches what programs do, such as a virus scanner | General > Login Items & Extensions > Endpoint Security Extensions |
| `network_extension` | one that is part of the network, such as a VPN | General > Login Items & Extensions > Network Extensions |

A line has the identifier of the app, or of the extension, and the name of the app. In `skip`, the name of the item has
`permission` or `extension` in front, such as `permission accessibility com.example.viewer`. `permission` is all of the
first four.

- **Only what is allowed is saved, for an app in `/Applications` that isn't Apple's.** What somebody refused isn't. What
  an app was allowed that is gone isn't either: macOS can keep that in its record.
- **What a program without an app was allowed isn't saved,** such as a command-line tool, and neither is what one of
  Apple's was, such as Terminal. The [log](cli.md#the-log) names each.
- **What you take back leaves the file at the next save,** and so does what an app was allowed that you removed.
- **Reading the four permissions needs [Full Disk Access](full-disk-access.md).** Without it, what is saved of them
  stays as it is. The extensions need no access.
- **kitroll saves nothing else that apps may use,** such as the camera, the microphone or your calendar. Most apps ask
  for that by themselves.

## What gitleaks skips

[gitleaks](https://github.com/gitleaks/gitleaks) scans every save, but not all of it. A secret in one of these is saved,
and nothing says so:

- **A line with `gitleaks:allow` in it,** such as in a comment that you wrote for another repo.
- **Some files, by their name,** whatever is in them: images, fonts, PDFs, Word and Excel files, files that end in
  `.bin` or `.exe`, `package-lock.json` and some other lock files, `go.mod`, `gitleaks.toml`, and anything in a
  `node_modules` folder. The whole list is in
  [gitleaks' own config](https://github.com/gitleaks/gitleaks/blob/master/config/gitleaks.toml), in `paths` under
  `[allowlist]`.

**A `.gitleaks.toml` at the top of the settings repo** takes the place of gitleaks' own rules in every save. Without
`useDefault = true` under `[extend]` in it, gitleaks looks for nothing but what the file names.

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

**A line counts for one Mac's folder only,** since the path has the Mac's name in it. If another Mac has the same text,
or takes it from this one with [`compare`](cli.md#compare), add a line for its folder too:

```
machines/laptop/files/.zprofile:generic-api-key:12
```
