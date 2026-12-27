# kitroll's command-line interface

This is kitroll's interface: its commands, options, output, exit codes and settings. A change to it changes this file in
the same pull request. Why kitroll works the way it does is in [design.md](design.md).

From 0.1.0 on, renaming or removing anything here, or changing what it means, is a breaking change. Adding a command,
an option, a setting or a JSON field isn't. The same goes for the [layout of the settings repo](settings-repo.md#layout)
and for the [keys of `kitroll.toml`](settings-repo.md#kitrolltoml).

## Commands

| Command | What it does | What it changes |
|---|---|---|
| [`kitroll add-mac`](#add-mac) | adds this Mac to the settings repo as a new one, and saves what is on it | the settings repo, `~/.kitroll` |
| [`kitroll restore-mac`](#restore-mac) | makes this Mac one that the settings repo has, and applies what it has. For a Mac that was wiped, or a new one in its place | this Mac, `~/.kitroll` |
| [`kitroll save`](#save) | shows what changed on this Mac, asks, and saves it | this Mac's folder in the settings repo |
| [`kitroll apply`](#apply) | shows what the settings repo has and this Mac doesn't, asks, and changes this Mac | this Mac |
| [`kitroll compare`](#compare) | shows what differs from another Mac in the settings repo, asks what to take, and gets it | this Mac, and its folder in the settings repo |
| [`kitroll checklist`](#checklist) | goes through what only you can do on this Mac, and opens the right place for each step | nothing |
| [`kitroll status`](#status) | shows what differs, what waits for an apply and what isn't saved | nothing |
| [`kitroll config`](#config) | shows the settings and where each came from | nothing |

`kitroll` with no command prints the help.

## Options on every command

| Option | What it does |
|---|---|
| `--config FILE` | reads this settings file instead of `~/.kitroll/config.toml` |
| `--quiet` | prints only problems: `!!` and `FAIL` lines, warnings and errors |
| `--verbose` | shows what kitroll does as it happens: the lines of [its log](#the-log), on standard error |
| `--version` | prints `kitroll <version>` and exits |
| `--help` | prints the help, for kitroll or for one command, and exits |

They work before or after the command: `kitroll --quiet config` and `kitroll config --quiet` are the same. An option
can't be shortened: `--quie` is an error.

`--config` changes which settings are read, not where kitroll keeps its logs.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | done |
| 1 | something failed, or [a question](#questions) got no answer: a `FAIL` line or `kitroll: error: ...` says what |
| 2 | wrong usage, such as an unknown command or option |
| 130 | stopped: with Ctrl+C, because its terminal was closed or the connection dropped (SIGHUP), or with `kill` (SIGTERM) |

A kitroll that is stopped cleans up first: it stops the program it was running, deletes its temporary files, and notes
what still waits. Under `nohup` it goes on after the connection has dropped.

## Output

**A result goes to standard output.** What a command found or did, item by item, is a report:

| Line | What it is |
|---|---|
| `==> <heading>` | what the lines under it are about |
| `    <item>` | one item |
| `    ok <item>` | it is as it should be |
| `    !! <item>` | worth knowing. The command can still pass |
| `    FAIL <item>` | it failed, and the command exits with 1 |

**A message about the run goes to standard error:** `kitroll: error: ...`, `kitroll: warning: ...`, or `kitroll: ...`
for a note.

The text is for people and can change in any version. Scripts use `--json` or the exit code.

If a program stops reading the output, as in `kitroll status | head -1`, that is no error, and the command goes on to
its end.

`--json` prints one JSON object, in UTF-8, and nothing else on standard output, and `--quiet` doesn't hide it. On an
error, standard output is empty. A script should ignore fields it doesn't know.

### Questions

A command that needs an answer asks on standard error, and reads the answer from standard input. It only asks when both
are a terminal, and without `--quiet`, so it never waits for an answer in a script. Every question has an option to use
instead, such as `--no-confirm`: with that one, a command goes ahead with what it lists, without asking. It is no answer
to anything else, such as what this Mac is called, or [whether somebody is signed in to the App
Store](apps.md#what-an-apply-does). Only the questions of [`checklist`](#checklist) have no option, since
they decide nothing. `restore-mac` leaves them out with `--no-confirm`.

| Question | Answers |
|---|---|
| `<question> [y/N]` | `y` or `yes`. `n`, `no` or only Return is a no |
| `<question> [<default>]` | a text. Only Return takes the default |
| `<question> [numbers such as 3 5-8, or Return for none]` | any numbers from the list above it, and ranges of them. Only Return picks none |
| `<question> [Return opens it, n is the next step, q stops]` | only Return, or one of the letters. Ctrl+D stops too |

An answer that doesn't fit is asked again, also if only a part of it is wrong. [`add-mac`](#the-list-in-your-editor)
also opens a list in your editor.

Without an answer, the command stops there and exits with 1, and the error names the option to use instead. Only
[`compare`](#compare) and [`checklist`](#checklist) do without one in a script: they show what differs or is left to do,
and that is no error.

```
kitroll: error: stopped: "Save this?" needs an answer. Give it at a terminal and without --quiet, or use --no-confirm
```

### Progress

In a terminal, work that takes longer than a second shows what is being done and for how long, such as
`kitroll: pulling the settings repo... 12s`. It is one line on standard error, and it is gone once the work is done.
`--quiet`, `--verbose` and `--json` turn it off.

An apply shows it without the time, as a line that stays as it is. Installing an app can ask for your password at the
terminal, and a line that moves would go over that question.

### The log

Every command writes a log to `~/.kitroll/logs/<date>-<time>-<command>-<process ID>.log`, such as
`20261223-183000-config-4242.log`. The newest 10 of each command are kept. A command that exits with 1 ends with where
its log is: `kitroll: the log is ...`. If the log can't be written, the command warns and carries on. The help, the
version and wrong usage leave none.

- **What is in it:** the command and kitroll's version, each program kitroll ran, with its arguments, its exit code and
  how long it took, what was printed and asked, and where in the code an error nobody expected came from. So it names
  apps, settings and folders, and also Terminal's profiles, input sources and the menu items that have a shortcut. It
  also names what an app has stored and isn't saved, with [the reason](app-settings.md#what-is-left-out), and what was
  allowed and [isn't saved](settings-repo.md#what-apps-were-allowed).
- **What never is:** the value of a setting, the answer to a question, your own steps for the checklist, what a program
  was given on standard input or in its environment, what it printed, and the text of a config file or of an app's
  export. `***` stands in the place of a value, and of what signs in to a host in a URL. The screen does show values,
  and the end of what a failed program printed.

`--verbose` shows the log's lines on standard error as they happen, and so does the environment variable
`KITROLL_DEBUG=1`. The format of the log can change in any version.

### The names of items

Each thing that kitroll saves has a name, which is the same in every command. It is also what goes under `skip` in
[`kitroll.toml`](settings-repo.md#kitrolltoml), and what `--take` of [`compare`](#compare) takes. The first word says
what it is:

| Item | Such as |
|---|---|
| a config file | `file .zprofile` |
| an app or tool, as in the `Brewfile` | `cask docker-desktop`, `brew gh`, `mas CotEditor`, `uv ruff`. [apps.md](apps.md) has all kinds |
| an app that Homebrew doesn't have, by its identifier | `app com.example.viewer` |
| a tool in `~/.local/bin`, which is named and not saved | `tool claude` |
| a macOS setting, by its domain and its name | `setting com.apple.dock tilesize`, and `setting com.apple.dock` for all of a domain. A shortcut, an input source, a modifier key or a profile has its own name after that, such as `setting com.apple.Terminal Window Settings My Profile`. [macos-settings.md](macos-settings.md) has all of them |
| a setting of an app that isn't Apple's, by the app's identifier and the name that the app gives it | `setting com.example.viewer zoom`, and `setting com.example.viewer` for all of the app's. [app-settings.md](app-settings.md) says what is saved |
| what an app exports itself, by the app's identifier | `export com.example.viewer`. It needs [two commands](app-settings.md#a-pair-of-commands) in `kitroll.toml` |
| a setting that needs an administrator, by its name in `checklist.toml` | `system remote_login`, `system power_ac_sleep`. [settings-repo.md](settings-repo.md#settings-that-need-an-administrator) has all of them |
| what an app was allowed, by the table in `checklist.toml` and the app's identifier | `permission accessibility com.example.viewer`, and `permission` for all of them. [settings-repo.md](settings-repo.md#what-apps-were-allowed) has the tables |
| a system extension that was approved, by the table and the extension's identifier | `extension network_extension com.example.tunnel.network` |

### Full Disk Access

macOS lets kitroll read or change some settings only if the app that kitroll runs in has Full Disk Access. If something
needs it, every command that looks at this Mac says so once, before it asks about what it found, and goes on with the
rest:

```
==> Full Disk Access
    !! skipped without Full Disk Access: setting com.apple.TextEdit, setting com.example.viewer
    !! to turn it on for Terminal, open System Settings > Privacy & Security > Full Disk Access. Then quit that app and open it again
    !! everything that runs in that app can then read your mail, messages and the like
```

- **It names the app that kitroll runs in,** if macOS says which one that is. Over SSH, it says where the switch for SSH
  is.
- **What an apply couldn't set is in it too,** if there is something to apply: the settings for accessibility can be read
  without Full Disk Access.
- **It is no error by itself,** and it is shown with `--quiet` too. `status --json` has it as the `advice` for each name.
- **What apps were allowed is in it as `permission`:** kitroll can read macOS's record of that only with Full Disk
  Access.
- **What `skip` names isn't in it.** `permission` under `skip` leaves out all that apps were allowed.
- **[`checklist`](#checklist) has it as a step instead,** if something waits for an apply because of it.

[full-disk-access.md](full-disk-access.md) says what else the access allows, and what works without it.

### Commands in `kitroll.toml`

An app that only exports its settings itself has [two commands](app-settings.md#a-pair-of-commands) in this Mac's
`kitroll.toml`. They run only once you have approved them on this Mac. `save` and `apply` are for that, and
[`restore-mac`](#restore-mac), since it ends with an apply: they show in full those that are new here or have changed,
and ask, before they look at the Mac:

```
==> New or changed commands in kitroll.toml
    !! export com.example.viewer: save: viewer --export "$KITROLL_FILE"
    !! export com.example.viewer: apply: viewer --import "$KITROLL_FILE"
Run these on this Mac, now and from then on? [y/N]
```

- **`--approve-commands` answers it,** in `save` and `apply`. The commands are shown all the same, also with `--quiet`,
  and then run. It is only about the commands: `save` and `apply` still ask about their list.
- **`--no-confirm` doesn't approve them.** It is about the list of changes. With only `--no-confirm` or `--quiet`, or
  without somebody to ask, as in a script, nothing new or changed runs. A line names the apps that this is about.
- **An approval counts until one of the app's two commands changes.** Until then they run in every `save` and `apply`,
  and `status`, `compare` and `checklist` run the one that exports. `~/.kitroll/approved.json` remembers it.
- **Without an approval, the rest goes on.** Those apps wait, and the next `save` or `apply` asks again. An apply that
  has something for one of them lists it as failed, with that reason.
- **No other command shows them, asks or approves.** `status` names the apps whose commands weren't approved.

In a command, a character that can't be seen is written out, such as `\x1b`.

## The commands

### add-mac

```
kitroll add-mac <repo-url> [--name NAME] [--no-confirm]
```

Adds this Mac to the settings repo as a new one, and saves what is on it. The settings repo is a private git repo of
your own. It can be empty: then this is the first Mac in it.

1. It clones the repo to `~/.kitroll/repo`.
2. It asks what this Mac is called, which is the name of its folder in the repo. Return takes the computer's name.
   `--name` answers it, and so does `machine.name` in the [settings](#settings). A name has small letters, digits and
   dashes.
3. It opens [a list of what it is going to save](#the-list-in-your-editor) in your editor. Delete the lines of what it
   shouldn't save, save the file and close it.
4. It says how much it saves and what you left out, and asks. The question names the Macs that the repo has, so that you
   see whether it is the right one.
5. It saves this Mac, as [`kitroll save`](#save) does, with a [`kitroll.toml`](settings-repo.md#kitrolltoml) that has
   every key explained, and what you left out under `skip`.
6. It writes `repo.url` and `machine.name` to the settings file.

```
$ kitroll add-mac https://github.com/you/my-macs.git --name laptop
kitroll: waiting until you close the list in your editor
==> To save
    2 apps, 1 setting, 14 app settings
    kitroll.toml: new
==> Left out from now on, under skip in kitroll.toml
    cask viewer
    setting com.example.viewer
Add this Mac to the settings repo as laptop, next to desktop? [y/N] y
==> Saved laptop: a new Mac, 2 apps, 1 setting, 14 app settings
    to keep config files too, list them in /Users/you/.kitroll/repo/machines/laptop/kitroll.toml, and run kitroll save
```

If it stops before the push, by an error or by a no, this Mac and the repo are as they were.

**With `--no-confirm`** it opens no editor and doesn't ask: it prints the list, and saves all of it. Without a terminal
it needs that option, and says so before it does anything.

It refuses:

- a repo that is public, or that it can't tell is private. That is checked again before every push;
- a URL that isn't an HTTPS or SSH one, or that has a user name, password or token in it. git has to be signed in
  already: kitroll never asks for a password;
- a name that the repo has. If this Mac is that one, use [`kitroll restore-mac`](#restore-mac);
- a Mac that is set up already.

#### The list in your editor

It has a line for each app and each setting, by the name that `skip` takes:

```
# 3 apps
brew gh
cask editor
cask viewer

# 1 setting
setting com.apple.dock tilesize  # 36.0

# 226 app settings
setting com.example.editor  # 14 app settings
#     fontSize, showRuler, tabWidth, theme, ...
setting com.example.viewer  # 212 app settings
#     ...
```

- **What you delete goes under `skip`** in this Mac's [`kitroll.toml`](settings-repo.md#kitrolltoml), so no later save
  takes it either. To save it after all, take it out there. What you leave in the list is saved.
- **The line of an app that isn't Apple's stands for all of its settings,** also those that it gets later. Their names
  are under it, so that you see whether something in there is private.
- **Lines that start with `#` don't count.** If you leave no other line, nothing is saved and this Mac isn't set up.
- **A line that isn't in the list doesn't count,** such as one with a typo or another value: the values are only there
  to read. kitroll names the line, and asks whether to stop there. After a yes nothing is saved and this Mac isn't set
  up. After a no the file opens again as you left it.
- **It is the editor that git opens.** `git var GIT_EDITOR` shows which one, and without a choice it is `vi`: `dd`
  deletes a line, `:wq` saves the file and closes it. One with a window of its own has to wait until you close the file:
  `git config --global core.editor "code --wait"`.
- **Only you can read the file,** and it is deleted once you close it. If the scan for secrets then stops the save, the
  next `kitroll add-mac` starts with the whole list again.

### restore-mac

```
kitroll restore-mac <repo-url> [--name NAME] [--no-confirm]
```

Makes this Mac one that the settings repo has, with its name and its folder, and applies what that has. It is for a Mac
that was wiped, or a new one in its place. It doesn't undo an apply: what one replaced is in `~/.kitroll/backup`, and no
command puts that back.

1. It clones the repo, as [`add-mac`](#add-mac) does.
2. `--name` says which Mac of the repo this one is, and so does `machine.name` in the [settings](#settings). Without
   either, it takes the only Mac in the repo, and says so. If there are several, it stops, and lists them with when each
   was last saved.
3. It writes `repo.url` and `machine.name` to the settings file. From here on, this Mac is set up.
4. It goes on as [`kitroll apply`](#apply) does: it lists what it would change on this Mac, asks, and does it.
5. It ends with [the checklist](#checklist), for what is left to you.

```
$ kitroll restore-mac https://github.com/you/my-macs.git --name desktop
==> This Mac is set up as desktop
    to do the rest later, run kitroll apply
==> To apply
    file .zprofile: new
    cask viewer: new
    setting com.apple.dock tilesize: new: 45.0
Apply this to this Mac? [y/N] y
==> Applying
    ok file .zprofile
    ok cask viewer
    ok setting com.apple.dock tilesize
==> Step 1 of 1: Clone your repos
Go on? [Return or n is the next step, q stops]
```

- **The checklist comes too if something failed, or if there was nothing to apply.** It doesn't after a no. If you stop
  it with `q`, `kitroll checklist` shows it again.
- **With `--no-confirm` or without a terminal,** it ends with one line in place of the checklist, which says how many
  steps that has. Your own `steps` count here, unlike in the line of [`apply`](#apply): none of them is done on a Mac
  that was just restored.
- **Nothing in the repo changes.** The folder stays as it is, and this Mac uses it from now on.
- **A name is for one Mac.** One that you keep using beside the other gets a name of its own, with
  [`add-mac`](#add-mac).
- **After a no, or if the apply is stopped, this Mac is set up all the same.** What wasn't applied waits for
  [`kitroll apply`](#apply), and a save before that leaves it in the folder.
- **With `--no-confirm` it applies what it lists without asking.** Without a terminal it needs that option, and says so
  before it does anything.
- **[Commands](#commands-in-kitrolltoml) in the `kitroll.toml` that it gets are new on this Mac,** so it shows them and
  asks. With `--no-confirm` they don't run, and it names them: `kitroll apply --approve-commands` runs them later.
- **The exit code is the one of the apply:** 1 if something failed there, although this Mac is set up.

If it stops before it says that this Mac is set up, this Mac is as it was.

It refuses the same repos, URLs and Macs as `add-mac`, and a name that the repo doesn't have.

### save

```
kitroll save [--no-confirm] [--approve-commands]
```

Makes this Mac's folder in the settings repo match the Mac. It gets what the repo has, lists what changed here, asks,
looks for secrets, commits to `main` and pushes.

```
$ kitroll save
==> To save
    kitroll.toml: changed
    file .vimrc: new
    file .zprofile: changed
==> Waiting for an apply
    file .gitconfig: it can't be written: Permission denied
Save this to the settings repo? [y/N] y
==> Saved desktop: 2 config files, kitroll.toml
```

| Under "To save" | What the save does |
|---|---|
| `new` | adds it to the folder |
| `changed`, or the old and the new value | records what this Mac has |
| `gone` | takes it out of the folder, because this Mac doesn't have it any more, `kitroll.toml` no longer lists the file or has the commands for it, or its address has [a sign-in](apps.md#what-is-saved) in it |
| `under skip` | takes it out of the folder, because `skip` in `kitroll.toml` names it, or because the app has [commands](#commands-in-kitrolltoml) now and it is one of its settings |

- **What waits for an apply stays in the folder.** [design.md](design.md#what-waits) says what waits and why.
- **Close your apps before,** since some store a change only as they quit.
  [app-settings.md](app-settings.md#close-your-apps-first) has more about that.
- **What it adds of an app is listed by name,** each setting on a line, so that you see what gets into the repo. What
  leaves the folder or waits is one line for each app, with how many settings that are:
  `setting com.example.viewer: 212 app settings: gone`.
- **An edit of this Mac's `kitroll.toml`** in `~/.kitroll/repo` is saved too. If it was also changed on GitHub, kitroll
  stops and says so.
- **It needs [gitleaks](https://github.com/gitleaks/gitleaks),** and saves nothing without it. If that finds a secret,
  nothing is committed, and the error says where it is.
  [settings-repo.md](settings-repo.md#when-gitleaks-takes-something-harmless-for-a-secret) says what to do.
- **If the push fails,** the save is committed on this Mac, and the next one pushes it.
- **If a part of the setup can't be read,** such as a config file without permission, or the apps on a Mac without
  Homebrew, that part is left alone, with a `FAIL` line, and the others are saved.
- **If an app's own export fails,** what the folder has of it stays, and waits with the reason. If the folder has
  nothing of it, the save says so right after you approved [the commands](#commands-in-kitrolltoml), and later `status`
  does.
- **Other Macs' folders are never changed.**

### apply

```
kitroll apply [--no-confirm] [--approve-commands]
```

Makes this Mac match its folder in the settings repo. It gets what the repo has, lists what it would change here, asks,
and does it.

```
$ kitroll apply
==> To apply
    file .vimrc: new
    file .zprofile: changed
==> Only on this Mac, and not saved
    file .gitconfig
Apply this to this Mac? [y/N] y
==> Applying
    ok file .vimrc
    ok file .zprofile
==> What this replaced is in /Users/you/.kitroll/backup/20260102-090000
```

- **It never removes what only this Mac has.** It lists it, and the next save adds it to the folder.
- **What it replaces is kept** in `~/.kitroll/backup/<time>`, laid out as a Mac's folder in the settings repo is. It is
  read again right before it is replaced, so an edit that you made while the question was open is there too. kitroll
  never deletes a backup. If it can't write one, it doesn't replace what would be in it.
- **A backup can hold private values,** since it also has what a save leaves out, such as an app's setting with an
  e-mail address in it. It stays on this Mac, in a folder that only you can open. Look at what is in it before you give
  it to somebody.
- **`changed` in the list can be about something that a save leaves out too,** or that macOS set by itself. `new` means
  that this Mac has nothing there.
- **If something fails, the rest goes on.** What failed is listed at the end, with why, and the exit code is 1. It waits
  for the next apply, and a save leaves it in the folder until then.
- **Apps are installed by Homebrew,** which can take long and may ask for your password. If some are from the App Store,
  kitroll first asks whether somebody is signed in there, and without a yes they wait.
  [apps.md](apps.md#what-an-apply-does) has the details.
- **macOS settings** are set together, and then the Dock, Finder and others that need it are restarted, once each. If
  one takes effect only after you sign out, the apply says so at its end, and names it.
  [macos-settings.md](macos-settings.md#when-a-setting-takes-effect) has the details.
- **The settings of an app that runs wait.** The apply names each one before the question, also with `--no-confirm` and
  `--quiet`. Close them and answer yes, and they get their settings in the same apply. kitroll never quits or starts an
  app. [app-settings.md](app-settings.md#close-your-apps-first) has the details.
- **The settings of an app are one line,** as in [`compare`](#compare), also when they fail or wait:

  ```
  ==> To apply
      setting com.apple.dock tilesize: 36.0 -> 45.0
      setting com.example.viewer: 212 app settings
  ==> Close these first, or their settings will wait
      !! Viewer is running
  Apply this to this Mac? [y/N]
  ```
- **An app with [commands](#commands-in-kitrolltoml) imports what was saved itself.** If that fails, the reason says
  where the file is, so that you can import it by hand.
- **What kitroll can't do itself is on [the checklist](#checklist),** and the apply ends with how many steps that has.
  It waits until this Mac has it. The checklist and [`status`](#status) have the value to set:

  ```
  ==> 2 steps are left to you: run kitroll checklist
  ```

  There is no such line if the only step is to apply again, since the apply has just listed what failed. Your own
  `steps` don't count either: kitroll can't tell whether they are done, and would name them after every apply.
- **If it is stopped halfway,** such as when an SSH connection drops, the rest waits for the next apply.
- **It changes nothing in the settings repo.**

### compare

```
kitroll compare [<mac>] [--take ITEM ...]
```

Shows what differs between this Mac, as it is now, and another Mac's folder in the settings repo, and asks what to take.
It gets what the repo has first. Without a name, it lists the Macs in the repo and changes nothing:

```
$ kitroll compare
==> Macs in the settings repo
    desktop, last saved 2 days ago
    laptop (this Mac), last saved 3 hours ago
```

What you choose is written to this Mac's folder, committed and pushed, and then applied to this Mac. Your answer is the
go-ahead: there is no second question. Nothing is chosen at first: just press Return to take nothing.

```
$ kitroll compare desktop
==> desktop, last saved 2 days ago
==> 1 config file
    1  file .zprofile: changed
==> 1 app
    2  cask docker-desktop: new
==> 2 settings
    3  setting com.apple.dock: all 2
    4    setting com.apple.dock autohide: new: on
    5    setting com.apple.dock tilesize: 32.0 -> 45.0
==> 1 system setting
    6  system remote_login: new: on
==> To take these, first edit /Users/you/.kitroll/repo/machines/laptop/kitroll.toml
    file .vimrc: add ".vimrc" to files
==> On this Mac, and not on desktop
    cask editor
Which of these do you want to take? [numbers such as 3 5-8, or Return for none] 1 3
==> Saved laptop: taken from desktop, 1 config file, 2 settings
==> Applying
    ok file .zprofile
    ok setting com.apple.dock autohide
    ok setting com.apple.dock tilesize
==> What this replaced is in /Users/you/.kitroll/backup/20260102-090000
```

A line with two values has this Mac's first, and then the other one's. Items that belong together also have one number
for all of them, such as the settings of the Dock: here, 3 is 4 and 5 together. An app that isn't Apple's is one line,
with one number for all of its settings and how many of them differ, such as `setting com.example.viewer: 212 app
settings`. If there is only one, the line is that setting, with its values. An app is also one line under "On this Mac,
and not on desktop".

- **`--take ITEM` answers the question,** with [the name](#the-names-of-items) of an item or of a group, as `skip` takes
  it. Repeat it for several: `kitroll compare desktop --take "cask viewer" --take "setting com.apple.dock"`. It is an
  error, before anything changes, if the other folder doesn't have one of them, if this Mac's `skip` names it, if it
  needs a line in `kitroll.toml` first, if its address has a sign-in in it, or if this Mac can't be read there. What
  this Mac has already is no error, and there is nothing to do for it. It also takes a single setting of an app that is
  one line in the list. Its name is in the other Mac's
  [`settings.toml` or `data/`](settings-repo.md#the-files-kitroll-writes).
- **Without a terminal and without `--take`** it shows what differs, changes nothing and exits with 0.
- **It only adds and changes.** What only this Mac has is listed without a number, and stays.
- **Nothing else is saved or applied.** What you changed on this Mac and didn't save is still not saved, and what waits
  still waits.
- **A config file has to be under `files` in this Mac's `kitroll.toml` first,** because kitroll never writes that file.
  Add what the list says, in the file it names, and run `compare` again. The edit doesn't have to be saved before: it
  goes into the same commit.
- **What another Mac's app exported needs that app's `save` and `apply` in this Mac's `kitroll.toml` first,** in the
  same way. The other Mac's `kitroll.toml` has them.
- **What `skip` names on this Mac isn't listed,** and neither is what has [a sign-in](apps.md#what-is-saved) in its
  address.
- **What it replaces is kept, and what fails or is left to you waits,** as in [`apply`](#apply).
- **The settings of an app that runs wait, as in `apply`.** Before the question, it names each app in the list that has
  to be closed, and with `--take` only those that you take from.
- **If it stops before the commit,** such as at a secret, this Mac and the repo are as they were. If it stops after
  that, such as when the push fails, what you took waits for [`kitroll apply`](#apply). The next save pushes it.
- **Harmless text that gitleaks takes for a secret** needs a line of its own in `.gitleaksignore`, also if there is one
  for the other Mac already: a line there counts for one Mac's folder.
  [settings-repo.md](settings-repo.md#when-gitleaks-takes-something-harmless-for-a-secret) has more about that file.
- **If a part of this Mac can't be read,** it is left alone, with a `FAIL` line, and you can take from the others.
- **The other Mac's folder is never changed.**

### checklist

```
kitroll checklist
```

Goes through what only you can do on this Mac, one step at a time: apps to download, what to allow an app, settings that
need an administrator, what an apply waits for, such as an app to close, and your own `steps` from
[`kitroll.toml`](settings-repo.md#kitrolltoml). [checklist.md](checklist.md) says what is on it, and why.
[`restore-mac`](#restore-mac) ends with it. It changes nothing and doesn't use the network: like [`status`](#status), it
goes by what the last save or apply got from the settings repo.

```
$ kitroll checklist
==> Step 1 of 2: download Viewer
    from https://example.com/download
Open this page? [Return opens it, n is the next step, q stops]
==> Step 2 of 2: Clone your repos
Go on? [Return or n is the next step, q stops]
```

- **Return opens the page, the app or the pane of System Settings, and goes on to the next step.** That one waits until
  you are back. `n` goes on without opening anything, and `q` stops.
- **Without a terminal it prints all steps,** asks and opens nothing, and exits with 0. That is also so if only the
  output isn't one, as in `kitroll checklist > steps.txt`: somebody has to see a step to answer the question about it.
- **With `--quiet` it says nothing about the steps,** and asks nothing. It prints only what went wrong.
- **If something doesn't open,** a `!!` line says so, and the list goes on. That is no error.
- **If a part of this Mac can't be read,** such as the apps on a Mac without Homebrew, a `FAIL` line says so and the
  exit code is 1. All steps of that part are on the list then, since kitroll can't see which ones are done.
- **It has no `--json`.** For a script, [`status --json`](#status) has what waits.

### status

```
kitroll status [--json]
```

Shows what a save would change, what waits for an apply, and what kitroll sees on this Mac and doesn't save. It changes
nothing and doesn't use the network, so it can't know what was pushed since the last save or apply. For an app with
[commands](#commands-in-kitrolltoml) that were approved on this Mac, it runs the one that exports its settings.

```
$ kitroll status
==> desktop, last saved 2 days ago
==> To save
    file .zprofile: changed
==> Waiting for an apply
    file .vimrc
==> Seen, not saved
    !! file .gitconfig: to keep it, add it to files in kitroll.toml
    !! setting com.example.viewer: no settings of Viewer found. Look for a config file in ~/.viewer
```

What is only different is under "To save", because kitroll can't tell which side is newer:
[an apply](design.md#which-side-wins) would put back what the folder has. The settings of an app that leave the folder
or wait are one line, as in [`save`](#save).

"Seen, not saved" also names each app that kitroll found no settings of, with
[where to look for them](app-settings.md#where-to-look). It does so each time. To hide a line, add its name to `skip` in
[`kitroll.toml`](settings-repo.md#kitrolltoml). What kitroll can't read without Full Disk Access isn't there, but in
[the message about that](#full-disk-access).

`--json` prints one JSON object, for scripts. It has names and no values. If a part of the setup can't be read, it
prints an error instead.

| Field | What it has |
|---|---|
| `machine` | this Mac's name |
| `last_saved` | when the last save that was pushed was made, in UTC, such as `2026-01-02T17:00:00Z`, or `null` if there is none |
| `pushed` | `false` if the last save couldn't be pushed yet |
| `to_save` | a list of `name` and `change`, which is `new`, `changed`, `gone` or `under skip` |
| `waiting` | a list of `name` and `why`, which is empty if it was never tried. For what is left to a person, it is what they have to do, without the value |
| `not_saved` | a list of `name` and `advice`. What kitroll can't read without [Full Disk Access](#full-disk-access) is here, with how to turn it on |

### config

```
kitroll config [--json]
```

Shows each setting, its value and where it came from: `default`, `file` or the environment variable.

```
Settings file: /Users/you/.kitroll/config.toml

repo.url      https://github.com/you/my-macs.git  file
machine.name  desktop                             KITROLL_MACHINE_NAME
```

With `--json`:

| Field | What it is |
|---|---|
| `file` | the settings file that was read, or `null` if there is none |
| `settings` | a list with the `key`, the `value` (`null` if there is none) and the `source` of each: `default`, `file` or `environment` |

## Settings

```toml
[repo]
url = "https://github.com/you/my-macs.git"

[machine]
name = "desktop"
```

| Key | Environment variable | What it is |
|---|---|---|
| `repo.url` | `KITROLL_REPO_URL` | the settings repo |
| `machine.name` | `KITROLL_MACHINE_NAME` | what this Mac is called: the name of its folder in the settings repo |

kitroll reads them from three places. A later one wins:

1. the defaults that ship with kitroll. Neither setting has a value there;
2. `~/.kitroll/config.toml`, or the file that `--config` or else `KITROLL_CONFIG` names, which has to exist;
3. environment variables. An empty one counts as not set.

These are errors, and all of them are shown at once:

- a setting or a `KITROLL_` variable that kitroll doesn't know;
- a value that isn't text;
- a `repo.url` with a user name, password or token in it, since git signs in by itself. An SSH URL can have its user
  name.

The settings file is this Mac's own. It is never synced.

### Other environment variables

| Variable | What it does |
|---|---|
| `KITROLL_CONFIG` | names another settings file, as `--config` does |
| `KITROLL_HOME` | names another home folder than `~/.kitroll` |
| `KITROLL_DEBUG` | any value but `0` does what `--verbose` does |
| `KITROLL_FILE` | names the file for an app's [`save` and `apply` commands](app-settings.md#a-pair-of-commands). Only kitroll sets it, for the command. If it is set before kitroll starts, such as in a shell where you tried a command, kitroll stops with an error |

## The home folder

`~/.kitroll` holds everything kitroll keeps on a Mac:

| Path | What it is |
|---|---|
| `config.toml` | the [settings](#settings) |
| `repo/` | the clone of the [settings repo](settings-repo.md) |
| `repo.new/` | the clone while `add-mac` or `restore-mac` is working on it |
| `backup/` | what each [apply](#apply) and [compare](#compare) replaced, in a folder for each. It can hold private values |
| `approved.json` | which [commands in `kitroll.toml`](#commands-in-kitrolltoml) may run on this Mac: a hash of them for each app, and not their text |
| `waiting.json` | what the folder in the settings repo has and this Mac never got, with why: [what waits](design.md#what-waits) |
| `logs/` | the [logs](#the-log) |
| `lock` | keeps two runs from overlapping: a second kitroll waits until the first one is done. An empty file that can stay, since a kitroll that ends lets go of it, also after a crash |
