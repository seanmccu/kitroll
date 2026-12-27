# Several Macs in one settings repo

How to keep several Macs in one [settings repo](settings-repo.md), with a desktop and a laptop as the example. The
options of each command are in [cli.md](cli.md), and why it works this way is in
[design.md](design.md#every-mac-is-separate). A change to how Macs use one repo changes this page in the same pull
request.

**Each Mac has a complete folder of its own, and shares nothing.** What you change on one stays there until you take it
over on another.

## Which command

`kitroll add` adds this Mac to the settings repo as a new one. `kitroll restore` restores one that the repo has.
Both run on the Mac itself, and take the repo's URL:

| This Mac | Command |
|---|---|
| is the first one, or one more | [`kitroll add`](cli.md#add) gives it a folder of its own, with what is on it now |
| is one that the repo has: it was wiped, or takes the place of an old one | [`kitroll restore`](cli.md#a-mac-that-was-wiped-or-replaced) gives it that one's name and folder, and gets what it has |

A new Mac that should be much like another one is one more: it starts with `kitroll add`, and takes what you want
from the other one with [`kitroll compare`](cli.md#compare).

## Set up the laptop like the desktop

The desktop is in the repo already. It has no screen, and is always on. The laptop is new. It needs
[what the first Mac needed](../README.md#start): Homebrew, gitleaks, and git that is signed in.
[The command for a new Mac](new-mac.md) installs that, without a URL. Add the laptop as it is, but for what you delete
from [the list](cli.md#the-list-in-your-editor) that opens:

```
kitroll add https://github.com/you/my-macs.git --name laptop
```

**Then copy what you want of the desktop's `kitroll.toml`,** by hand: `kitroll compare` doesn't bring that file along.
It has the desktop's `files` and `skip`, the pages to download apps from, and the commands of apps. Both are in
`~/.kitroll/repo/machines`, as `desktop/kitroll.toml` and `laptop/kitroll.toml`. Here, only this line goes to the
laptop:

```toml
files = [".gitconfig", ".zprofile"]
```

**And take the rest from the desktop's folder:**

```
$ kitroll compare desktop
==> desktop, last saved 2 days ago
==> 2 config files
     1  file .gitconfig: new
     2  file .zprofile: new
==> 3 apps
     3  brew gh: new
     4  cask docker-desktop: new
     5  cask viewer: new
==> 3 settings
     6  setting com.apple.dock: all 2
     7    setting com.apple.dock autohide: new: on
     8    setting com.apple.dock tilesize: new: 45.0
     9  setting com.apple.finder ShowPathbar: new: on
==> 2 system settings
    10  system power_ac_sleep: new: 0
    11  system remote_login: new: on
Which of these do you want to take? [numbers such as 3 5-8, or Return for none] 1-3 5 7 9
==> Saved laptop: taken from desktop, 2 config files, 2 apps, 2 settings, kitroll.toml
==> Changing this Mac
    ok file .gitconfig
    ok file .zprofile
    ok brew gh
    ok cask viewer
    ok setting com.apple.dock autohide
    ok setting com.apple.finder ShowPathbar
```

**Leave out what is only right for the desktop:**

| What | Why | Such as |
|---|---|---|
| settings that go with a display | a size that is right on a large one is too large on a laptop | `setting com.apple.dock tilesize` |
| power | a Mac that is always on never sleeps, and a laptop should. The other way round, a desktop can't have a laptop's settings for the battery, so they would wait there until you add them to `skip` | `system power_ac_sleep`, `system power_battery_displaysleep` |
| what makes the Mac reachable | without a screen it is the only way in. A laptop that you carry around is better off without it | `system remote_login`, `system screen_sharing` |
| apps for one place | they belong to what only that Mac does, or to what is connected to it | `cask docker-desktop` |

The laptop can have its own in place of these. If you choose another Dock size there, its next save adds that.

## Each Mac by itself

From then on, use `kitroll save` and `kitroll restore` on each Mac as if it was the only one.

- **Both work only with this Mac's folder.** An app that you install on the laptop goes to `machines/laptop/`, and the
  desktop doesn't get it.
- **It doesn't matter which Mac saves first,** or how long another one hasn't. None can undo what another one saved.
- **`kitroll.toml` is each Mac's own as well.** A config file that you list on the laptop isn't listed on the desktop.
- **A line in `.gitleaksignore` counts for one Mac's folder.** So harmless text that both Macs have needs
  [a line for each](settings-repo.md#when-gitleaks-takes-something-harmless-for-a-secret).

A change that you want on both, you make on one and take over on the other.

## Take something over later

The desktop has a new app and a changed `.zprofile`, and you want both on the laptop. Save the desktop first, since the
laptop only sees what is in the repo. Then use [`kitroll compare`](cli.md#compare) on the laptop:

```
$ kitroll compare desktop
==> desktop, last saved just now
==> 1 config file
    1  file .zprofile: changed
==> 2 apps
    2  cask docker-desktop: new
    3  cask editor: new
==> 1 setting
    4  setting com.apple.dock tilesize: 36.0 -> 45.0
==> 2 system settings
    5  system power_ac_sleep: new: 0
    6  system remote_login: new: on
==> On this Mac, and not on desktop
    cask slides
Which of these do you want to take? [numbers such as 3 5-8, or Return for none] 1 3
==> Saved laptop: taken from desktop, 1 config file, 1 app
==> Changing this Mac
    ok file .zprofile
    ok cask editor
==> What this replaced is in /Users/you/.kitroll/backup/20260102-090000
```

- **What you take is saved in the laptop's folder and set on the laptop,** without a second question. The desktop's
  folder is never changed.
- **It only adds and changes.** What only the laptop has stays, such as `cask slides`.
- **What differs on purpose is listed every time,** such as the size of the Dock here. Leave it. What the laptop should
  never have can go under `skip` in its `kitroll.toml`, and then it isn't listed.
- **A config file has to be under `files`** in the laptop's `kitroll.toml` first. One that isn't has no number, and
  kitroll says which line to add.
- **`kitroll compare` without a name** lists the Macs in the repo, each with when it was last saved.

## When a Mac is wiped or replaced

If the Mac still works, save it before you wipe it, and look at what `kitroll status` lists as seen and not saved.

Then restore it:

```
$ kitroll restore https://github.com/you/my-macs.git --name desktop
==> This Mac is set up as desktop
    to do the rest later, run kitroll restore
==> To restore
    file .gitconfig: new
    file .zprofile: new
    ...
Restore this on this Mac? [y/N]
```

- **Nothing in the repo changes.** The folder stays as it is, and this Mac uses it from now on.
- **A yes brings everything back that kitroll can.** Then it goes through [the checklist](checklist.md) with you, for
  what only you can do. After a no, `kitroll restore` does it later. A save before that takes nothing out of the folder:
  what this Mac doesn't have yet waits.
- **A new Mac in place of an old one is the same.** A name is for one Mac: if you keep using the old one too, the new
  one gets a name of its own, with `kitroll add`.

## Remove a Mac that nobody uses

kitroll never changes another Mac's folder, so it doesn't remove one either. Do it with git, on a Mac that you still
use:

```
cd ~/.kitroll/repo
git pull
git rm -r machines/laptop
git commit -m "Remove the laptop"
git push
```

- **Until that is pushed, kitroll saves and restores nothing on this Mac.** It stops at changes that aren't its own.
- **Take the laptop's lines out of `.gitleaksignore` too,** if it has any. Commit and push that as well.
- **The folder stays in git's history,** so you can still get it back.
- **On a Mac whose folder is gone, kitroll only stops with an error.** So remove only one that nobody uses any more.
