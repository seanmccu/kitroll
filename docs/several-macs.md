# Several Macs in one settings repo

How to keep several Macs in one [settings repo](settings-repo.md), with a desktop and a laptop as the example. The
options of each command are in [cli.md](cli.md), and why it works this way is in
[design.md](design.md#every-mac-is-separate). A change to how Macs use one repo changes this page in the same pull
request.

**Each Mac has a complete folder of its own, and shares nothing.** What you change on one stays there until you take it
over on another.

## Which command

`kitroll add` adds this Mac to the settings repo as a new one. `kitroll setup` sets up this Mac from one in the repo.
Both take the repo's URL:

| This Mac | Command | Its folder in the repo |
|---|---|---|
| is the first one, or is already set up the way you want it | [`kitroll add`](cli.md#add) | a new one, with what is on this Mac now |
| is new, and should be much like one in the repo | [`kitroll setup`](cli.md#setup), and a new name | a new one, which starts as a copy |
| was wiped, or takes the place of one that is no longer used | [`kitroll setup`](cli.md#setup), and yes to whether it replaces that one | the one of that Mac |

## Set up the laptop as a copy

The desktop is in the repo already. It has no screen, and is always on. The laptop is new. It needs
[what the first Mac needed](../README.md#start): Homebrew, gitleaks, and git that is signed in.

```
$ kitroll setup https://github.com/you/my-macs.git
Does this Mac replace desktop, last saved 2 days ago, and use its folder from now on? [y/N] n
What is this Mac called? It is the name of its folder in the repo [your-macbook-air] laptop
==> To copy from desktop, with its kitroll.toml
==> 2 config files
     1  file .gitconfig
     2  file .zprofile
==> 3 apps
     3  brew gh
     4  cask docker-desktop
     5  cask viewer
==> 3 settings
     6  setting com.apple.dock: all 2
     7    setting com.apple.dock autohide: on
     8    setting com.apple.dock tilesize: 45.0
     9  setting com.apple.finder ShowPathbar: on
==> 2 system settings
    10  system power_ac_sleep: 0
    11  system remote_login: on
Which of these don't belong on this Mac? [numbers such as 3 5-8, or Return for none] 4 8 10-11
==> Saved laptop: a copy of desktop, 2 config files, 2 apps, 2 settings
==> This Mac is set up as laptop
    to do the rest later, run kitroll apply
==> To apply
    file .gitconfig: new
    file .zprofile: new
    brew gh: new
    cask viewer: new
    setting com.apple.dock autohide: new: on
    setting com.apple.finder ShowPathbar: new: on
Apply this to this Mac? [y/N]
```

A yes installs and sets what it lists. After a no, `kitroll apply` does it later.

**A copy takes along everything in the desktop's folder:** its apps, settings and config files, what is left to a
person, and its `kitroll.toml` with your `files`, your `skip` and the pages to download apps from.

**Take out what is only right for the desktop:**

| What | Why | Such as |
|---|---|---|
| settings that go with a display | a size that is right on a large one is too large on a laptop | `setting com.apple.dock tilesize` |
| power | a Mac that is always on never sleeps, and a laptop should. The other way round, a desktop can't have a laptop's settings for the battery, so they would wait there until you add them to `skip` | `system power_ac_sleep`, `system power_battery_displaysleep` |
| what makes the Mac reachable | without a screen it is the only way in. A laptop that you carry around is better off without it | `system remote_login`, `system screen_sharing` |
| apps for one place | they belong to what only that Mac does, or to what is connected to it | `cask docker-desktop` |

The laptop can have its own in place of these. If you choose another Dock size there, its next save adds that.
[cli.md](cli.md#as-a-copy-of-another-mac) says what else to know about what you take out, such as a config file.

## Each Mac by itself

From then on, use `kitroll save` and `kitroll apply` on each Mac as if it was the only one.

- **Both work only with this Mac's folder.** An app that you install on the laptop goes to `machines/laptop/`, and the
  desktop doesn't get it.
- **It doesn't matter which Mac saves first,** or how long another one hasn't. None can undo what another one saved.
- **`kitroll.toml` is each Mac's own as well,** also after a copy. A config file that you list on the laptop isn't
  listed on the desktop.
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
==> What this replaces is in /Users/you/.kitroll/backup/20260102-090000
==> Applying
    ok file .zprofile
    ok cask editor
```

- **What you take is saved in the laptop's folder and applied,** without a second question. The desktop's folder is
  never changed.
- **It only adds and changes.** What only the laptop has stays, such as `cask slides`.
- **What differs on purpose is listed every time,** such as the size of the Dock here. Leave it. What the laptop should
  never have can go under `skip` in its `kitroll.toml`, and then it isn't listed.
- **A config file has to be under `files`** in the laptop's `kitroll.toml` first. One that isn't has no number, and
  kitroll says which line to add.
- **`kitroll compare` without a name** lists the Macs in the repo, each with when it was last saved.

## When a Mac is wiped or replaced

If the Mac still works, save it before you wipe it, and look at what `kitroll status` lists as seen and not saved.

Then set it up in its own place:

```
$ kitroll setup https://github.com/you/my-macs.git --from desktop --replace
==> This Mac is set up as desktop
    to do the rest later, run kitroll apply
==> To apply
    file .gitconfig: new
    file .zprofile: new
    ...
Apply this to this Mac? [y/N]
```

- **`--replace` deletes nothing.** The folder stays as it is, and this Mac uses it from now on. Without the option, you
  are asked.
- **A yes brings everything back.** After a no, `kitroll apply` does it later. A save before that takes nothing out of
  the folder: what this Mac doesn't have yet waits.
- **A new Mac in place of an old one is the same,** if you no longer use kitroll on the old one. Two Macs with one
  folder undo each other's saves. If you keep both, give the new one a new name, and it starts as a copy.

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

- **Until that is pushed, kitroll saves and applies nothing on this Mac.** It stops at changes that aren't its own.
- **Take the laptop's lines out of `.gitleaksignore` too,** if it has any. Commit and push that as well.
- **The folder stays in git's history,** so you can still get it back.
- **On a Mac whose folder is gone, kitroll only stops with an error.** So remove only one that nobody uses any more.
