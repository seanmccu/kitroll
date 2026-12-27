# The checklist

Some of what makes up a Mac only a person can set up. `kitroll checklist` has it as one list: it shows one step at a
time, and opens the right page or pane for it. This page says what is on the list, and why kitroll leaves it to you.
[cli.md](cli.md#checklist) has the command.

`kitroll restore` with a URL, on a Mac that was wiped or replaced, ends with the list. Later, it ends with one line that
says how many steps there are.

```
$ kitroll checklist
==> Step 1 of 4: download Viewer
    from https://example.com/download
Open this page? [Return opens it, n is the next step, q stops]
==> Step 2 of 4: run sudo pmset -c sleep
    with this value (minutes until the Mac sleeps: 0 is never): 0
Go on? [Return or n is the next step, q stops]
==> Step 3 of 4: set Remote Login
    in System Settings > General > Sharing: on
    then close it with Done: until then, no other pane opens
Open System Settings? [Return opens it, n is the next step, q stops] n
==> Step 4 of 4: Clone your repos
Go on? [Return or n is the next step, q stops]
```

## What is left to you

In this order. Only the step to run `kitroll restore` again can come earlier:

| Step | Why kitroll doesn't do it | What it opens |
|---|---|---|
| sign in to the App Store, if apps from there wait | it needs your password | the App Store |
| download an app | Homebrew doesn't have it, and a page to download from is made for people | the page under [`download`](apps.md#apps-you-installed-by-hand) in `kitroll.toml` |
| turn on [Full Disk Access](full-disk-access.md), if something waits for it | macOS lets only a person do it, and it allows a lot more than kitroll needs | its pane in System Settings, or the one of Remote Login if you are connected with SSH |
| close an app whose settings wait | it could have something open that isn't saved | nothing |
| import what an app exported, if its own command couldn't | only the app can read the file | the app |
| [run `kitroll restore` again](#what-waits-for-a-restore), if something waits for that | what it waits for is a step before it | nothing |
| approve an app's [system extension](settings-repo.md#what-apps-were-allowed), and open the app before that | macOS lets only a person do it | the list for that kind of extension in System Settings |
| allow an app [Accessibility, Input Monitoring, Screen Recording or Full Disk Access](settings-repo.md#what-apps-were-allowed) | the same | its pane in System Settings |
| set a [setting that needs an administrator](settings-repo.md#settings-that-need-an-administrator), with the value | a wrong one can lock you out of a Mac that you can't sit at, and they are few | its pane in System Settings. For a power setting it is a command, which you run yourself |
| [your own steps](#your-own-steps) | only you know them | nothing |

Four more are rare. If the settings repo has something that this kitroll doesn't know, the step is to update kitroll. If
its `Brewfile` has [a line that could run a command](apps.md#what-a-restore-does), the step is to correct that. If it
has [a tap or a tool with a sign-in in its address](apps.md#what-is-saved), the step is to add that yourself. And if the
repo has something that `kitroll.toml` no longer asks for, the step says what to add there, in case you want it back.
That is a [config file](settings-repo.md#config-files) that isn't under `files` any more, or [what an app
exported](app-settings.md#a-pair-of-commands) without the commands for it. The next save takes either out.

- **What this Mac has already isn't on the list,** and neither is what `skip` names. Your own steps always are: kitroll
  can't see whether they are done.
- **If kitroll can't tell whether something is done, it stays on the list.**
- **Steps that open the same place are one,** such as two settings of the firewall, or all apps that need Accessibility:

  ```
  ==> Step 1 of 3: allow Accessibility (or Device Control and Data Access) in System Settings > Privacy & Security
      for Editor
      for Viewer
  Open System Settings? [Return opens it, n is the next step, q stops]
  ```

- **What apps were allowed is on the list until kitroll can see that it is allowed here.** For the permissions, it needs
  Full Disk Access to see that. Without it, those steps stay, also once you have done them.
- **kitroll remembers no answer.** Run the command again to see what is left.

## What waits for a restore

What a restore couldn't get waits for the next one. If you have to do something before that, it is a step of its own,
such as to close an app. After those comes one step to run `kitroll restore`, which says how much waits. The steps that
have nothing to do with it are after that, since they can need what the restore gets: if only apps wait, it is right
after the downloads.

- **What failed for another reason has no step of its own.** `kitroll restore` said why, and `kitroll status` still
  does.
- **A step for something that waits is gone once this Mac has it,** also if you did it by hand.
- **If kitroll can't tell whether this Mac has something, it isn't a reason to restore.** A restore could put back what
  is older.

## Your own steps

What only you know goes under `steps` in [`kitroll.toml`](settings-repo.md#kitrolltoml), in the order in which you want
to do it:

```toml
steps = ["Enter the license of Viewer", "Clone your repos"]
```

macOS lets only a person do some more things, and kitroll doesn't know about those yet. Write down the ones that you
need:

- sign in, such as to your Apple Account and your password manager;
- allow an app anything else under Privacy & Security, such as the camera. Most apps ask for that by themselves;
- have an app open at login, if it has no setting of its own for that.

Never write a secret there, such as the license itself: the file is in the settings repo.

## What it opens

- **Nothing opens before you press Return.** The page to download an app from is shown above the question.
- **Only a web page is opened for a download,** one that starts with `https://` or `http://`. `kitroll.toml` can come
  from another Mac or from GitHub, and any other address could start an app. It is shown, and not opened.
- **It opens on the Mac's own screen,** also if you are connected with SSH. With a remote desktop you see it.
- **An app opens only for an import by hand,** and only one that is on this Mac. kitroll goes by its identifier.
- **If it doesn't open,** the step says so, and has all you need to do it by hand.
- **The addresses are for macOS 27.** The panes for the settings that need an administrator were each opened there once.
  So were the four for permissions and, of the lists of extensions, the one for network extensions. Those for camera,
  driver and endpoint security extensions are made the same way, and nobody has opened them yet. The address of the App
  Store is from macOS's own files. The one for the firewall opens Network, with Firewall one click away. Nobody has
  tried them on macOS 26. There, and on a macOS after 27, a pane can have another name, or a step can open another
  pane. The text says where to go.
- **Accessibility can have another name,** so the step has both. macOS 27.2 calls it Device Control and Data Access.
  The [notes for 27.3](https://developer.apple.com/documentation/macos-release-notes/macos-27_3-release-notes)
  split that into System & App Protection Override, and Accessibility.
- **Remote Login and Screen Sharing open in a sheet,** a window over the pane. Close it with Done before you go on:
  while it is open, macOS opens no other pane, and doesn't say so. kitroll can't see it, so the step says it.
