# App settings

kitroll saves the settings of the apps that aren't Apple's, and sets them on another Mac. It knows no app by name: the
rules on this page are the same for every app. A change to them changes this page in the same pull request.

Those of macOS and of Apple's own apps are another list, in [macos-settings.md](macos-settings.md).

## The ways to keep an app's settings

| The app keeps its settings | What you do |
|---|---|
| where macOS has a place for them, named after the app's identifier | nothing. That is [the automatic way](#the-automatic-way), and the rest of this page is about it |
| in a file of its own, such as `~/.config/example/config.toml` | list the file under `files` in [`kitroll.toml`](settings-repo.md#kitrolltoml) |
| in a database, or anywhere else that only the app can read | nothing yet. If the app can export and import its settings itself, two commands in `kitroll.toml` will do that. They come with [#15](https://github.com/seanmccu/kitroll/issues/15). Until then, export and import them by hand |

### Which one an app needs

1. **Look at what a save takes.** `kitroll status` lists each setting of an app by its name, the first time that the app
   is saved. If you find what you set in the app there, you are done.
2. **If it isn't there, look at what was left out.** Run `kitroll status --verbose`, and look for lines such as
   `com.example.viewer: windowStyle isn't saved: the app's own state`. [What is left out](#what-is-left-out) says why.
3. **If the app isn't listed at all, or only with things you never set, look for a file.** Common places are a folder in
   `~/.config`, one with a dot in front in the home folder, and `~/Library/Application Support/<app>`. A text file that
   changes when you change a setting is the one to list. Never list a database or a whole folder.
4. **If there is none, look for an export** in the app's own menus or settings.

This prints an app's identifier: `osascript -e 'id of app "Viewer"'`.

These were looked at on one Mac, on 24 December 2026. It was only a look at what is saved: setting them on another Mac
hasn't been tried yet with these apps.

| App | Identifier | What keeps its settings |
|---|---|---|
| AutoRaise | `com.sbmpost.AutoRaise` | the automatic way: 5 of the 5 values it stores |
| BetterDisplay | `pro.betterdisplay.BetterDisplay` | the automatic way: 537 of 652. Most are about the displays of that one Mac, so leave it out on a Mac with others |
| BetterTouchTool | `com.hegenberg.BetterTouchTool` | the automatic way has 30 of 81, and few of them are what you set in it. Those are in its database, so export them by hand |
| CotEditor | `com.coteditor.CotEditor` | not looked at: [macOS protects them](#apps-that-macos-protects), so kitroll needs Full Disk Access for the automatic way |
| ProRDP | `com.prordp.prordp` | the automatic way: 4 of 8 |
| Tailscale | `io.tailscale.ipn.macsys` | the automatic way: 6 of 20 |
| VS Code | `com.microsoft.VSCode` | a file: `Library/Application Support/Code/User/settings.json` |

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
- **An app with `save` and `apply` in `kitroll.toml` isn't saved this way,** since it is to export its settings itself.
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
  `windowStyle` and `selectedTheme`, or with a name that ends in `Count` or `Version`, such as `maxItemCount`;
- a switch with a word for a secret or a person in its name, such as `showAccountName` and `rememberPassword`;
- colors, fonts and shortcuts that an app keeps as binary data;
- whether an app looks for updates by itself, if it uses Sparkle for that, and macOS's own switches for one app, such
  as `ApplePressAndHoldEnabled`.

**Saved, though it shouldn't be.** Add these to `skip`:

- state with a name that doesn't say so, such as which pane was open. It shows up as a change that you didn't make;
- a secret with fewer than 20 characters, or a number, under a name that says nothing.

So look at the list before you say yes to the first save of an app. Two more things stand behind the rules:
[gitleaks](https://github.com/gitleaks/gitleaks) scans every save, and the settings repo has to be private.

## What an apply does

It sets what the folder has, and leaves the app's other settings as they are. An app that has all of it already isn't
touched. One that was never opened on this Mac has the settings when it starts for the first time.

- **An app that runs is quit for that moment, and started again.** Otherwise it would write its own settings over the
  new ones, at the latest when it quits. That goes for menu bar apps and apps without a window too. It starts behind the
  others, without the documents that were open, unless it opens those again itself.
- **It names them before it asks,** also with `--yes` and `--quiet`:

  ```
  ==> To apply
      setting com.example.editor theme: light -> dark
      setting com.example.viewer: 212 app settings
  ==> Running now
      !! Viewer: quits while its settings are set, and is started again
  Apply this to this Mac? [y/N]
  ```

  To leave an app alone, answer no and add it to `skip`. No other app is quit, also not one that you open after that
  list: its settings wait.
- **It needs no permission from macOS** to quit an app, and asks nothing on the screen.

The settings of an app wait, and the others go on, if:

| Why | What to do |
|---|---|
| the app isn't on this Mac | nothing, if the same apply couldn't install it either: the next one tries both again. Otherwise install it, and apply again |
| kitroll runs in it, such as in the terminal that you use. The list before the question says so | run kitroll in another terminal, or over SSH |
| it didn't quit within 60 seconds. It can be asking about unsaved changes, or something starts it again at once | quit it yourself, and apply again. kitroll never forces an app to quit |
| macOS protects its settings | see [below](#apps-that-macos-protects) |

**If an app couldn't be started again,** the apply fails with the command that starts it. Its settings are set then, so
the next apply finds nothing to do for it.

### On a Mac without a screen

The app that is quit can be the one that you reach the Mac through, such as a remote desktop server or a VPN. The
connection drops then, and kitroll goes on without it: it sets the settings, starts the app again and finishes the
apply. Connect again, and read what came of it in the newest log in `~/.kitroll/logs`, or with `kitroll status`.

- **Look at the list before you say yes.** If the app can't start again, there has to be another way in, such as SSH.
- **An app that asks something as it quits** waits for an answer that nobody can give. kitroll gives up after 60
  seconds, and leaves its settings as they were. If somebody answers later, the app quits and stays closed. The apply
  says how to start it.
- **To keep such an app out of it,** put it under `skip` and set it up by hand.

## Apps that macOS protects

macOS doesn't let every program read the settings of some apps, such as many of those from the App Store.
`kitroll status` names them. To let kitroll read them, give the app that it runs in, such as Terminal, Full Disk Access
in System Settings > Privacy & Security, and open that app again. Over SSH, it is a switch of Remote Login: Allow full
disk access for remote users.

- **That is for everything that runs there,** not only for kitroll. If you don't want that, set these apps up by hand.
- **Until then, what is saved of such an app stays in the folder,** and waits.
