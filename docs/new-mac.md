# Set up a new Mac

One command installs what kitroll needs and kitroll itself, and restores the Mac from your
[settings repo](settings-repo.md). It is `setup.sh` in this repo. A change to what it does changes this page in the same
pull request.

```
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/seanmccu/kitroll/main/setup.sh)" setup https://github.com/you/my-macs.git --name desktop
```

| After `setup` | What it does |
|---|---|
| the URL of your settings repo | it runs [`kitroll restore`](cli.md#a-mac-that-was-wiped-or-replaced) with it |
| `--name NAME` | which Mac in the repo this one is. Not needed if there is only one |
| nothing | it stops once kitroll is installed, and names the two commands to go on with. This is for your first Mac, or for [one more](several-macs.md#which-command) |

**It needs a Mac with Apple silicon and macOS 26 or newer.** On any other it stops at its start, before it installs or
asks for anything.

## What it does

1. **It asks for [Full Disk Access](full-disk-access.md),** if the app that it runs in doesn't have it, and opens System
   Settings > Privacy & Security > Full Disk Access. Turn it on for that app, such as Terminal, quit the app, open it
   again and run the same command. You can go on without it: kitroll then names what it skips.
2. **It installs [Homebrew](https://brew.sh),** with Homebrew's own installer, which brings Apple's command line tools
   and git. That needs an administrator's password.
3. **It installs `gh`, `gitleaks`, `mas` and `uv`** with Homebrew.
4. **It signs in to GitHub** with `gh`, if your settings repo is there: it shows a code, which you enter in a browser on
   any device. git then signs in with `gh` too, which is a line in `.gitconfig`. `gh` asks about that first: take the
   answer that it recommends.
5. **It installs kitroll** with uv, at the version that the script names.
6. **It runs `kitroll restore`,** which has questions of its own: whether to run the commands in your
   `kitroll.toml`, whether to restore what it lists, and whether somebody is signed in to the App Store, if apps from
   there are on the list. Sign in before you say yes to that, or say no and do it later. It ends with
   [the checklist](checklist.md): what only you can do, one step at a time. On a Mac that is set up already it runs
   it without the URL.

What is there already stays as it is. Each step says how long it took.

**Installing the apps takes longest, and comes last.** Before that, somebody has to be there for the questions. During
it, Homebrew can ask for the password again, for apps that need an administrator. It waits until somebody answers.

## If it stops

**Run the same command again.** It goes on where it stopped, also after you closed the window, or if the connection
dropped.

**On a new Mac, something often waits at the end,** such as the settings of an app that its installer has just started:
kitroll never quits an app. That is no error. kitroll says what waits and why, and `kitroll restore` goes on with it.

## If the window doesn't find `kitroll`

On a new Mac, the window that you ran the script in doesn't know yet where kitroll is. Then the script ends with the
line to run first:

```
==> kitroll isn't on your PATH yet. To go on in this window, run this first
    /opt/homebrew/bin/uv tool update-shell && exec /bin/zsh -l
```

- **The first half adds kitroll's folder to your `PATH`,** for every new window. The script doesn't do that itself,
  since it changes a file in your home folder that you may keep in the settings repo. It is left out if new windows find
  kitroll already.
- **The second half starts your shell again,** in the same window. Opening a new window does the same.

## Over SSH

It works, but for what needs the Mac's screen:

- **Full Disk Access** for SSH is [a switch of Remote Login](full-disk-access.md#how-to-turn-it-on). Then connect again.
- **Apple's command line tools** can need a window, if macOS doesn't offer them for download. Then the script stops, and
  says to run `xcode-select --install` on the Mac's screen.

## What it never does

- It doesn't store the administrator's password, and it answers none of kitroll's questions.
- It uninstalls nothing, and doesn't choose a name for the Mac.

## While this repo is private

The command above can't download the script without a sign-in, so for now it takes three. The script skips what the
first two did:

```
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
```

```
/opt/homebrew/bin/brew install gh && /opt/homebrew/bin/gh auth login --hostname github.com --git-protocol https --web
```

```
/bin/bash -c "$(/opt/homebrew/bin/gh api repos/seanmccu/kitroll/contents/setup.sh -H 'Accept: application/vnd.github.raw')" setup https://github.com/you/my-macs.git --name desktop
```
