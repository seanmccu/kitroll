# Full Disk Access

macOS keeps the settings of some apps from other programs. The app that kitroll runs in needs Full Disk Access to reach
them. This page says what that is for, what else it allows, how to turn it on, and what works without it.

## What it is for

| What | Without Full Disk Access |
|---|---|
| the settings of some of Apple's apps, such as TextEdit | kitroll can't read or set them |
| the [settings of some other apps](app-settings.md), such as many of those from the App Store | the same |
| the settings for [accessibility](macos-settings.md#comappleuniversalaccess) | kitroll can read them, so a save has them. It can't set them |
| [what apps were allowed](settings-repo.md#what-apps-were-allowed), such as Accessibility | kitroll can't read it. It never sets it, so a new Mac needs the access only to see which steps are done |

## What else it allows

**It isn't for kitroll alone.** macOS gives it to an app, such as Terminal, and with that to everything that runs in
there: every command, every script, and all that they start. All of it can then read your mail, your messages, what
other apps keep, and Time Machine backups, and macOS doesn't ask you again.

If you don't want that, leave it off, and set up by hand what kitroll skips. Or turn it on for a save or a restore, and
off again afterwards.

## How to turn it on

macOS never asks for it. A person has to turn it on, on the Mac's screen, which can be over a remote desktop.

**For the app that kitroll runs in, such as Terminal:**

1. Turn it on for that app in System Settings > Privacy & Security > Full Disk Access.
2. Quit that app and open it again. It has the access only from its next start on.

**For SSH:**

1. Turn on "Allow full disk access for remote users", in the details of Remote Login in System Settings > General >
   Sharing. That is for everything that runs over SSH.
2. Connect again.

## What works without it

Everything else. Each command says once what it skips, in [a message](cli.md#full-disk-access) that also says which app
needs the access and how to turn it on, and goes on with the rest. If something waits for a restore because of it, it is
a step of [the checklist](checklist.md) too, which opens the right pane. If another app was allowed Full Disk Access on
the Mac that was saved, both are one step.

- **What is saved of it already stays in the settings repo,** and waits. kitroll never takes it for something that you
  removed.
- **To leave something out for good,** add its name to `skip` in [`kitroll.toml`](settings-repo.md#kitrolltoml), such as
  `setting com.example.viewer`. Then the message doesn't name it any more.
- **With Full Disk Access there is no message.**
