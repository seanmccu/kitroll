# App settings

kitroll saves the settings of the apps that aren't Apple's, and sets them on another Mac. It knows no app by name: the
rules on this page are the same for every app. A change to them changes this page in the same pull request.

Those of macOS and of Apple's own apps are another list, in [macos-settings.md](macos-settings.md).

## Close your apps first

**Quit the apps that you want to keep the settings of before a save or an apply.** kitroll never quits or starts one.

- **Before a save,** because some apps store a change only as they quit. A save takes what each app has stored so far,
  and doesn't check whether it runs.
- **Before an apply,** because an app that runs has its own settings in memory, and many write them all as they quit.
  That would undo what was set. So the settings of an app that runs wait, and [the apply](#what-an-apply-does) names it
  before it asks.

Closing an app's window isn't enough. Quit it from its menu, or from its icon in the menu bar. Some apps refuse to quit
when macOS asks them to, and quit only from their own menu, such as Tailscale. An app with
[a pair of commands](#a-pair-of-commands) can have to be open instead, such as [BetterTouchTool](#bettertouchtool).

## The ways to keep an app's settings

| The app keeps its settings | What you do |
|---|---|
| where macOS has a place for them, named after the app's identifier | nothing. That is [the automatic way](#the-automatic-way), and most of this page is about it |
| in a file of its own, such as `~/.config/example/config.toml` | list the file under `files` in [`kitroll.toml`](settings-repo.md#kitrolltoml) |
| in a database, or anywhere else that only the app can read | if the app can export and import its settings itself, add [a pair of commands](#a-pair-of-commands) to `kitroll.toml`. If not, there is no way: set the app up by hand |

### Which one an app needs

[Quit the app](#close-your-apps-first), and look at what `kitroll status` says of it:

1. **It lists each setting by its name,** the first time that the app is saved. If you find what you set in the app
   there, you are done. If not, `kitroll status --verbose` has [what was left out](#what-is-left-out), in lines such as
   `com.example.viewer: windowStyle isn't saved: the app's own state`.
2. **It says `no settings of Viewer found`,** or lists only things that you never set. Then look for a file. A text file
   that changes when you change a setting is the one to list. Never list a database or a whole folder.
   [Where to look](#where-to-look) has the places.
3. **There is no such file.** Look for an export that a command can start: a command-line tool that comes with the app,
   or what the app offers to AppleScript (File > Open Dictionary in Script Editor). If there is only one in the app's
   menus, export and import by hand.
4. **There is nothing to keep,** or no way to. Add the app to `skip` in [`kitroll.toml`](settings-repo.md#kitrolltoml),
   by the name in the line, or `status` names it each time:

   ```toml
   skip = ["setting com.example.viewer"]
   ```

This prints an app's identifier: `osascript -e 'id of app "Viewer"'`.

### Where to look

`kitroll status` names the apps that it found no settings of, and up to three places where they can be:

```
==> Seen, not saved
    !! setting com.example.editor: no settings of Editor found. If the app can export them, add a pair of commands to kitroll.toml
    !! setting com.example.viewer: no settings of Viewer found. Look for a config file in ~/Library/Application Support/Viewer
```

- **They come from Homebrew,** which has a list of what belongs to each app that it can install. kitroll names only what
  is there on this Mac, without caches, logs and the like. That is a hint: not every place has settings in it.
- **An app can have no place,** if Homebrew doesn't have the app, or has it only in somebody's tap. Then look for a
  folder with the app's name in `~/.config`, in `~/Library/Application Support`, or with a dot in front in your home
  folder.
- **`~/Library/Containers/<identifier>`** has all files of an app that macOS keeps in a sandbox. kitroll names it if
  there is no other place. To save a file in there, kitroll can need [Full Disk Access](#apps-that-macos-protects).
- **An app isn't named** once a file in one of its places is under `files`, or once it has a pair of commands. Also not
  while the settings repo has settings of it: those are listed as what they are, such as waiting for an apply.

### Some apps that were tried

All but CotEditor and VS Code were tried on 24 December 2026, in a virtual Mac with one display: their settings were
saved, deleted and applied, and then looked for in the app itself. Nobody signed in, entered a license or agreed to any
terms there.

| App | Identifier | What keeps its settings | On a new Mac |
|---|---|---|---|
| AutoRaise | `com.sbmpost.AutoRaise` | the automatic way. The app had them | Homebrew doesn't have it: install it by hand, and apply again. Set its shortcut by hand, and allow it under Accessibility |
| BetterDisplay | `pro.betterdisplay.BetterDisplay` | the automatic way. The app had them: a virtual display, and the brightness of a real one | [with other displays](#betterdisplay), add it to `skip` |
| BetterTouchTool | `com.hegenberg.BetterTouchTool` | the automatic way has only some of its preferences, and the app had those. Its triggers are in a database, so it needs a pair of commands | what [its pair](#bettertouchtool) needs, with somebody at the screen |
| CotEditor | `com.coteditor.CotEditor` | not tried: [macOS protects them](#apps-that-macos-protects), so kitroll needs Full Disk Access for the automatic way | |
| ProRDP | `com.prordp.prordp` | the automatic way saves them. **Not seen in the app:** it does nothing before somebody agrees to its terms | agree to its terms, and look whether your settings are there |
| Tailscale | `io.tailscale.ipn.macsys` | the automatic way. The app had the one that shows without signing in: no Dock icon | its installer starts it. So quit it from its own menu, and apply again. Then allow its VPN, and sign in |
| VS Code | `com.microsoft.VSCode` | not tried. A file: `Library/Application Support/Code/User/settings.json` | |

**The first start of an app that Homebrew installed needs you:** macOS asks once, on the screen, whether to open it. The
virtual Mac had nobody to answer, so the mark that makes macOS ask was taken off BetterDisplay, BetterTouchTool and
ProRDP there.

#### BetterDisplay

- **Its settings for a display go by a number that it gives each one,** and not by which display it is. What tells them
  apart looks private, so it isn't saved. With other displays, a setting can land on the wrong one. That wasn't tried.
- **It changes some values by itself,** such as `displayConfigurationId` when it starts again with a virtual display. At
  its first start on a new Mac, it adds dozens. They are listed as changes to save.

## The automatic way

kitroll looks at every app in `/Applications`, and one folder deeper, that isn't Apple's. It reads what the app has
stored in the place that macOS gives it, and saves what counts as chosen. Nobody picks settings one by one.

- **The name of a setting** is `setting`, the app's identifier and the name that the app gives it, such as
  `setting com.example.viewer zoom`. `setting com.example.viewer` stands for all of an app's.
- **To leave one out,** or all of an app, add that name to `skip` in
  [`kitroll.toml`](settings-repo.md#kitrolltoml).
- **A default that an app wrote itself is saved too.** Most apps keep their defaults in themselves, and store a setting
  only once you change it. Some store all of them, and nothing shows who did. kitroll has no list of an app's defaults,
  as it has for macOS.
- **What System Settings keeps for one app is saved with it:** your shortcuts for its menu items
  (`NSUserKeyEquivalents`) and the language that you chose for it (`AppleLanguages`).
- **A path in your home folder** is saved with `~` in place of the folder, also inside a list or a dictionary. So it
  works on a Mac where your account has another name.
- **An app with `save` and `apply` in `kitroll.toml` isn't saved this way.** It exports
  [its settings itself](#a-pair-of-commands).
- **Not read:** what an app stores for one Mac only (`defaults -currentHost`), and what several apps of one developer
  share (an app group). Nor apps in `~/Applications`.

In the settings repo, they are in `settings.toml` and `data/`:
[settings-repo.md](settings-repo.md#the-files-kitroll-writes) has the format.

## What is left out

An app keeps its settings, its own state and sometimes a secret in one place, and nothing there says which is which. So
rules go by the name and the value of each. The log names what was left out, with one of these reasons, and never has a
value:

| Reason | What it is | Such as |
|---|---|---|
| the app's own state | where windows are and what is open or selected in them, dates and times, counters and versions, what the app did or showed once, and what macOS and Sparkle keep there by themselves | `NSWindow Frame Main`, `launchCount`, `didShowWelcome`, `lastUpdate` |
| may be private | a name with a word for a secret, a purchase or a person, whatever its value is. Also binary data, e-mail addresses, a URL with a sign-in in it, and long random text | `apiToken`, `licenseKey`, `userEmail` |

- **If something in a dictionary or a list would be left out, all of it is.** The app may not work with half of it.
- **A setting that is on or off is kept** if its name only has a word such as `Window`, `Selected` or `profile`:
  `reopenWindows` can't be a position.
- **If the name may be private itself,** the log says `a setting whose name may be private` in its place.

### Known wrong decisions

No rule is right about every app. **Left out, though you may have chosen it.** Set these by hand on a new Mac:

- anything but a switch with a word such as `Window`, `Selected`, `profile` or `session` in its name, such as
  `windowStyle`, `selectedTheme` and `menuLevelWindowStream`, or with a name that ends in `Count` or `Version`, such as
  `maxItemCount`;
- a switch with a word for a secret or a person in its name, such as `showAccountName` and `rememberPassword`;
- colors, fonts and shortcuts that an app keeps as binary data;
- whether an app looks for updates by itself, if it uses Sparkle for that, and macOS's own switches for one app, such
  as `ApplePressAndHoldEnabled`.

**Saved, though it shouldn't be.** Add these to `skip`:

- state with a name that doesn't say so, such as which pane was open, or a counter called `displayConfigurationId`. It
  shows up as a change that you didn't make;
- a secret with fewer than 20 characters, or a number, under a name that says nothing.

So look at the list before the first save of an app. [`kitroll add-mac`](cli.md#the-list-in-your-editor) opens it in
your editor, with the names of an app's settings under its line, and what you delete there is never saved. A later
[`kitroll save`](cli.md#save) lists each new setting before it asks. Two more things stand behind the rules:
[gitleaks](https://github.com/gitleaks/gitleaks) scans every save, and the settings repo has to be private.

## What an apply does

It sets what the folder has, and leaves the app's other settings as they are. An app that has all of it already isn't
touched. One that was never opened on this Mac has the settings when it starts for the first time.

- **It names the apps to close before it asks,** also with `--no-confirm` and `--quiet`:

  ```
  ==> To apply
      setting com.example.editor theme: light -> dark
      setting com.example.viewer: 212 app settings
  ==> Close these first, or their settings will wait
      !! Viewer is running
  Apply this to this Mac? [y/N]
  ```

  Close them and answer yes, and they get their settings in the same apply. An app that has all of its settings already
  isn't named.
- **It looks again right before it sets an app's settings,** and leaves the app alone if it runs then. That goes for
  menu bar apps and apps without a window too.
- **It starts no app.** Open them again yourself, and they have the settings.

The settings of an app wait, and the others go on, if:

| Why | What to do |
|---|---|
| the app isn't on this Mac | nothing, if the same apply couldn't install it either: the next one tries both again. Otherwise install it, and apply again |
| it is running. It can also be one that the apply has just installed: some installers start their app | close it, and apply again |
| it is running, and kitroll runs in it, such as in the terminal that you use | close it, and run kitroll in another terminal or over SSH |
| kitroll can't tell which apps are running | apply again. The reason says what failed |
| macOS protects its settings | see [below](#apps-that-macos-protects) |

### On a Mac without a screen

The app to close can be the one that you reach the Mac through, such as a VPN or a remote desktop server. Closing it
ends your connection, and kitroll doesn't start it again. So for such an app, do one of these:

- **Close it and apply over a connection that doesn't need it,** such as SSH in the same network, and then start it
  again. `osascript -e 'quit app "Viewer"'` asks an app to quit, and `open -a Viewer` starts it.
- **Leave it out:** put it under `skip`, and set it up by hand.

## A pair of commands

For an app that keeps its settings where only the app can read them, and that can export and import them. You say how,
with two commands in [`kitroll.toml`](settings-repo.md#kitrolltoml), under the app's identifier.
[BetterTouchTool](#bettertouchtool) has a real pair. The simplest one looks like this:

```toml
[app."com.example.viewer"]
save = '''viewer --export "$KITROLL_FILE"'''
apply = '''viewer --import "$KITROLL_FILE"'''
```

- **`save` writes the app's settings to the file that `$KITROLL_FILE` names.** kitroll keeps that file as it is, with
  any defaults in it, and doesn't look inside. In the settings repo it is `data/<identifier>/export`.
- **`apply` reads them from the file that `$KITROLL_FILE` names.** It gets a copy, so it can't change the settings repo.
- **In every command, the item is `export` and the app's identifier,** such as `export com.example.viewer`. No command
  shows what is in the file, only that it is new or has changed. To leave it out, add that name to `skip`: then neither
  command runs.
- **What kitroll saved of the app by itself before,** its `setting` items, counts as under `skip` from then on. The next
  save takes it out of the settings repo, an apply doesn't set it, and `compare` doesn't offer what another Mac has of
  it.
- **An app that isn't in `/Applications`,** or one folder deeper, is left alone. `status` names it.
- **Never write a secret in a command.** kitroll.toml is committed. And look at an export yourself before you save it
  for the first time: it can have a license in it. [gitleaks](https://github.com/gitleaks/gitleaks) scans it as it does
  the other files, and may not find one.

### How the commands run

- **With `/bin/sh -c`, in your home folder,** and without a terminal. Each has 60 seconds.
- **The file is in a new folder that only you can read,** and that is deleted afterwards with all that is in it. So a
  command can put other files next to it, such as one with the ending that the app wants:
  `cp "$KITROLL_FILE" "$KITROLL_FILE.json" && viewer --import "$KITROLL_FILE.json"`.
- **`save` runs each time that kitroll looks at this Mac:** in `status`, `save`, `apply` and `compare`, and once more
  after each import. So it should only read the app's settings.
- **kitroll never quits or starts the app for it.** Whether the app has to be open or closed for its export and its
  import depends on the app. kitroll doesn't check it, so look in the app's own documentation, and write it in a comment
  at the pair.

### Before a command runs for the first time

`kitroll.toml` can come from another Mac or from GitHub. So kitroll runs a pair of commands only after it has shown both
in full on this Mac, and you approved them:

```
$ kitroll save
==> New or changed commands in kitroll.toml
    !! export com.example.viewer: save: viewer --export "$KITROLL_FILE"
    !! export com.example.viewer: apply: viewer --import "$KITROLL_FILE"
Run these on this Mac, now and from then on? [y/N]
```

- **Only `save` and `apply` ask,** once for all that are new, before they look at this Mac.
- **`--approve-commands` of `save` and `apply` is a yes without the question.** It shows the commands too, and then runs
  them. `--no-confirm` isn't one: it is only about the list of changes.
- **An approval counts until one of the app's commands changes.** Then both are shown again.
- **Without an approval, the rest goes on.** What the app exports waits, and the next `save` or `apply` asks again. To
  end that, take the commands out, or add the item to `skip`.
- **`status` and `compare` never ask.** They run what was approved. `status` names an app whose commands weren't, and
  `compare` can take what another Mac has of it, which then waits for an apply.

### When a command fails

A command fails if it ends with another exit code than 0, or takes longer than 60 seconds. `save` also fails if it
leaves no file, or an empty one. And `apply` also fails if the app didn't take the file:
[kitroll checks that](#how-kitroll-checks-an-import). Only this one app is left alone then:

| What failed | What happens |
|---|---|
| `save` | what the settings repo has of the app stays. `kitroll status` names the app, with the reason |
| `apply` | the item waits for the next apply. The reason says where the saved file is, so that you can import it by hand |

- **To see why, run the command yourself:** `KITROLL_FILE=/tmp/export sh -c '<command>'`. An apply also shows the errors
  that the command printed.
- **After 60 seconds, macOS can be waiting for an answer.** The first time that a command controls another app, as with
  `osascript`, macOS asks on the Mac's screen whether it may. On a Mac without a screen nobody sees that. Connect with
  Screen Sharing or a remote desktop and answer it, or look in System Settings > Privacy & Security > Automation. The
  answer counts for the app that kitroll runs in, such as Terminal, so macOS can ask again when you use SSH.
- **`apply` runs also if `save` fails on this Mac.** An app that was never opened may have nothing to export. There is
  nothing of it in the backup then.

### How kitroll checks an import

Some apps report no error when they imported nothing, such as one that asks about it on the screen, where nobody
answers. The next save would then put what the app still has in place of what you saved. So after each import, kitroll
runs `save` once more:

- **It has to work, and to differ from what the app exported before.** Otherwise the item waits, a save leaves what is
  in the settings repo, and the reason says what kitroll knows.
- **If the app had nothing to export before,** as on a new Mac, it is enough that it has something now.
- **An app that takes its settings only once it is started again** waits until then. Start it again, and the next
  `status`, `save` or `apply` finds that it has them.

### If an export is never the same

Some apps write the date of the export in it, or an ID that is new each time. Then every save finds a change. kitroll
can't tell that from a real one, so let the `save` command take it out. For a date in a JSON file, with `jq`, which
comes with macOS:

```toml
save = '''viewer --export "$KITROLL_FILE.json" && jq 'del(.exportedAt)' "$KITROLL_FILE.json" > "$KITROLL_FILE"'''
```

Don't take a line out of a JSON file with `sed`: if it is the last one of its group, the file isn't valid any more.

To find out what differs, export twice and compare the files with `diff`. If the file is a zip archive, unpack it there:
an archive has the time of each file in it.

- **If it differs each time, kitroll also can't tell whether an import worked.** It then looks as if it did.
- **Take out what belongs to one Mac too,** such as an ID of the Mac or how often the app was started. Otherwise the
  export on another Mac is never the same as the one that is saved. A second apply there changes nothing, so it counts
  as failed, and what you change in the app isn't saved any more.
- **If an export waits and the app has what you want,** delete `data/<identifier>/export` in this Mac's folder on
  GitHub. The next save adds what the app exports now.

### BetterTouchTool

The app has a command of its own, `bttcli`. This pair keeps the triggers and preferences of its preset `Default`:

```toml
[app."com.hegenberg.BetterTouchTool"]
save = '''
PATH="/Applications/BetterTouchTool.app/Contents/SharedSupport/bin:$PATH"
bttcli export_preset name=Default outputPath="$KITROLL_FILE.json" includeSettings=1 && sleep 2 &&
jq 'del(.BTTPresetUUID, .BTTGeneralSettings["BTTNumberOfStarts", "BTTDidRegisterForUpdateStats"])' \
  "$KITROLL_FILE.json" > "$KITROLL_FILE"'''
apply = '''
PATH="/Applications/BetterTouchTool.app/Contents/SharedSupport/bin:$PATH"
bttcli import_preset path="$KITROLL_FILE"'''
```

- **The app has to be open,** also for `status` and `compare`. While it is closed, `save` fails, and what the settings
  repo has of it stays.
- **Turn `bttcli` on first, on each Mac:** in the app's settings, under Scripting > Command Line. Then quit the app, and
  open it again.
- **An import needs somebody at the screen once,** which can be over a remote desktop. The app asks "Import Preset?".
  Answer "Import and do not ask again" within 30 seconds. If you are too late, choose Cancel, and apply again.
- **If nobody answers,** `bttcli` reports no error. [kitroll notices](#how-kitroll-checks-an-import), since the app
  exports nothing while it asks.
- **`save` waits 2 seconds,** since `bttcli` ends before the app has written the file. Then it takes out three values
  that [would never be the same](#if-an-export-is-never-the-same): an ID that is new in each export, how often the app
  was started, and the version of the app.

What was tried is the export, a second save that finds nothing, and an import that nobody answered. **An import that
somebody answered hasn't been tried.** If the item still waits after one, import the file by hand: the reason in
`kitroll status` says where it is.

## Apps that macOS protects

macOS doesn't let every program read the settings of some apps, such as many of those from the App Store.
`kitroll status` names them. To let kitroll read them, give the app that it runs in, such as Terminal, Full Disk Access
in System Settings > Privacy & Security, and open that app again. Over SSH, it is a switch of Remote Login: Allow full
disk access for remote users.

- **That is for everything that runs there,** not only for kitroll. If you don't want that, set these apps up by hand.
- **Until then, what is saved of such an app stays in the folder,** and waits.
