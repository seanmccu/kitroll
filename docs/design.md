# kitroll design

This is the design kitroll is built to. Issues and pull requests can point at its sections; a change to the design
changes this file in the same pull request. What is decided but not built yet is in
[issue 9](https://github.com/seanmccu/kitroll/issues/9), and moves here with the change that builds it.

## Macs only

kitroll sets up Macs. Windows and Linux keep apps and settings in other ways, so each would be another product.

## Python

kitroll started as bash for Macs and PowerShell for Windows, and was started over in Python before anything was
released.

- **The data is property lists.** The bash code already handed every one of them to a Python helper.
- **What comes next is hard in bash:** one interface for apps, settings and files, and comparing Macs item by item.
- **It is set up like the maintainer's other command-line tools,** so they can share code and rules.

The old code is in the history, up to commit 236a0d6.

## A log without values

Every command leaves a log, so that one that failed doesn't have to fail again to be understood. A log can go with a bug
report, and kitroll handles what is private: the values of settings, config files and what apps export. So a log names
things and never has what is in them. [cli.md](cli.md#the-log) lists what is left out.

- **The code that has a value says so,** where it hands the value on: to a program, to a report or in an error. A filter
  that looks for secrets in finished lines would miss one it doesn't know.
- **An error nobody expected is logged without its text,** only with where it came from. Python's errors quote what they
  couldn't read, and that can be a value. The screen shows the text.

## A setting kitroll doesn't know is an error

The settings say which repo and which Mac's folder kitroll works on. With a typo in one, kitroll would go on as if it
wasn't set, so it stops instead and names it. The settings file is one Mac's own, so no other version of kitroll on
another Mac writes to it.

## Every Mac is separate

Each Mac has a folder of its own in the settings repo, with its complete setup. `save` and `restore` use only that one,
so no Mac can change or undo another, and there is no order between them. A Mac gets something from another only when
its user [takes it](#taking-something-from-another-mac). What is in a folder is in [settings-repo.md](settings-repo.md).

A setup that Macs share, with each one's differences on top, was weighed and not chosen: every change would raise the
question whether it is for all Macs or for one, and a wrong answer spreads a change nobody wanted, or hides one.

## A Mac is set up once all of it worked

`add` and a `restore` with a URL work in a draft of the clone, `~/.kitroll/repo.new`, which gets its real name as the
last step. So a Mac that has `~/.kitroll/repo` is set up, and there is nothing in between to repair: one that failed is
run again. What `restore` changes on this Mac comes after that step. If it fails or is stopped, `kitroll restore`
without a URL goes on with it.

## Two commands to start with

Somebody who starts kitroll on a Mac wants one of two things, and each is a command that takes the URL of the settings
repo: `kitroll add` adds this Mac to it as a new one, and `kitroll restore` restores one that the repo has.

- **`restore` is one command, with and without a URL.** It does the same both times: it makes this Mac match its folder.
  With a URL, it first makes this Mac one that the repo has. There were two, `restore-mac` and `apply`, and nearly all
  that `apply` was for is to go on with a restore: each Mac has a folder of its own, and `compare` brings what it takes
  to the Mac itself. And `restore` is the opposite of `save`, which `apply` wasn't.
- **It isn't an undo,** though the name can sound like one. It lists what it would change and asks, so whoever expected
  one sees that before anything changes.
- **`add` isn't `save` with a URL.** The first save asks for a name, opens the editor and makes `kitroll.toml`. Only the
  URL would tell the two apart, and the help would have no line for a new Mac.
- **`add` can sound like adding an app.** An argument that is no URL is an error that says what the command is for.
- **It isn't `init`.** In chezmoi, `init` with a repo sets up a new machine from it, which is `restore` here.
- **The first Mac isn't a case of its own.** It is added like every later one, so nobody has to know what the repo has
  to pick a command.
- **`add` names the Macs in the repo in its question.** Somebody with more than one settings repo sees there that it
  is the wrong one.
- **What `add` saves is edited in the user's editor,** as a commit message is in git's. The first save has
  everything that kitroll found, and it is the one to leave things out of: what was pushed once stays in the history.
  - **A yes or no is too little for it.** Whoever finds one private name in 300 lines would have to answer no, find out
    how `skip` works, and start over.
  - **Numbers to pick, as in `compare`, are for taking a few things out of many.** Here most of it is wanted. A list
    that is longer than the screen is hard to pick numbers from, and an editor can search in it.
  - **A pull request would come too late:** what is on its branch is in the repo already.
  - **What was deleted goes under `skip`,** or the next save would add it. It is one rule for all, and the file says so.
  - **The names of an app's settings are comments under its line.** They are what shows that something private is in
    there. A line for each would be hundreds of lines to go through for one that is wrong.
  - **An unknown line is an error.** It can be a line that was changed by accident. Taken for a deleted one, it would
    leave something out that nobody wanted to leave out.
  - **There is one question after it.** Closing an editor isn't a yes: with `vi` it is what somebody does who wants out.
    For the same reason the editor's exit code says nothing, unless it couldn't be started. Apple's `vi` ends with 1
    after any typo, also if the file was saved after it.
- **`restore` with a URL makes this Mac the one by that name.** There is one Mac for each name, so the name says all
  there is to say, and it asks nothing before the restore. It changes nothing in the repo, so nothing there can be lost.
- **A new Mac that should be like another one is still a new one.** It starts with `add`, and takes what it wants
  with [`compare`](#taking-something-from-another-mac). That it starts with a copy of the other one's folder was
  built and taken out again: it needs a question to tell the two cases apart, and a second way to leave things out.
- **With several Macs and no name, `restore` stops and lists them.** It doesn't ask: the name is as short as an
  answer, and the command is then the same in a script.
- **`add` never takes over a folder.** A name that the repo has is an error, which names `restore`.
- **With a URL, it ends with [the checklist](#the-checklist-comes-from-the-parts),** since somebody who restores a Mac
  is there to set it up. It doesn't after a no: what is left depends on the restore. The lock is released before it, or
  the step to run `kitroll restore` in another terminal would wait for the checklist.
- **It says how to go on later before it changes this Mac,** since nothing after that is sure to be shown: the question
  can be answered with a no, and the run can be stopped or lose its connection.
- **Without a terminal, a `restore` with a URL checks at its start that it can do without its question.** Otherwise a
  script would leave a Mac that is set up, and has nothing restored.
- **With a URL there is no waiting list at first,** so everything in the folder that differs
  [waits](#what-waits). It removes a list that is there from an earlier time. That one could say that
  nothing waits, and the next save would empty the folder.

## One command for a new Mac

`setup.sh` installs what kitroll needs and kitroll, and hands over to `kitroll restore`. [new-mac.md](new-mac.md)
says what it does.

- **It is a bash script,** because a new Mac has nothing else: Python and git come only with Apple's command line tools.
  So it does as little as it can, and all that is about the setup itself is kitroll's.
- **It keeps no notes on how far it got.** Each step looks whether its result is there, so a run that was stopped, and a
  step that somebody did by hand, are the same to it.
- **It is started with `/bin/bash -c "$(curl ...)"`,** as Homebrew's installer is, and not with a pipe. A pipe would be
  its input, and nobody could answer a question. Its last line starts it, so half a download does nothing.
- **It installs one kitroll, which it names.** Homebrew and the tools are the newest, as
  [apps](#homebrew-installs-the-apps) are.
- **Full Disk Access comes first,** since macOS gives it only to an app that starts after it was turned on.
  [kitroll says it too](#full-disk-access-is-said-once), but only after the install and the sign-in. macOS has no way to
  ask whether it is on, so the script looks whether it could read a file that needs it. It isn't the list of these
  permissions itself (`TCC.db`): Apple's notes for macOS 27.0 say that apps can no longer access it directly, so the
  script doesn't rely on it.
- **The password is asked by `sudo`, and the script never has it.** While Homebrew is being installed, the script keeps
  `sudo` from forgetting it, and then makes it forget. During the apps, Homebrew asks again: it makes `sudo` forget the
  password before its own first use. Storing it, or turning that off, would leave the Mac open to all that is installed.
- **A restore that leaves something waiting isn't an error of the script,** though kitroll exits with 1. On a new Mac it
  is normal, and the Mac is set up.
- **It has no log.** What it runs shows its output as always, and kitroll logs what it does.

## Taking something from another Mac

With a complete folder for each Mac, a change that is wanted on every Mac is made once and then taken on each of the
others. `kitroll compare` keeps that small: it lists what differs from another Mac, and one answer saves and restores
what was chosen.

- **It compares this Mac as it is now,** and not its folder. What was changed here and not saved yet counts, so nothing
  is offered that this Mac has already.
- **It only adds and changes.** That another Mac doesn't have something is no reason to remove it here. It is listed, so
  that nobody has to look for it.
- **Nothing is chosen at first.** The two Macs differ on purpose, and most of the list is that.
- **An app that isn't Apple's is one line,** with one number for all of its settings. It can have
  hundreds, and nobody goes through those one by one. What doesn't belong on another Mac is mostly a whole app, such as
  one that is about a Mac's displays. If only one setting differs, the line is that setting with its value: it is as
  short, and says more. macOS's own settings are listed one by one, since a person knows them and picks from them.
- **The part says that its groups are only taken as a whole,** with a field of its items (`whole`), since the core knows
  no part by name. It is only about the list: `--take` and `skip` still take the name of one item.
- **In the other commands such an app is one line too,** for what comes from the folder, leaves it or waits. Only what a
  save adds is listed one by one, because that is where somebody can see that something private gets into the repo. In
  [the list of `add`](#two-commands-to-start-with), the names under an app's line are for that. The commit's message
  and `status --json` have a line for each as well: they are a record, and not a list to read.
- **The answer is the go-ahead.** The list shows the old and the new value, so a second question would ask the same.
- **The folder comes first, and then the Mac.** So the secret scan, the commit and the push, which can say no, come
  before anything on the Mac changes.
- **The [waiting list](#what-waits) comes before the folder.** In between, the folder has something this Mac doesn't. If
  the run stops there, the next save would take that for something that was removed, and drop it.
- **If nothing was committed, the waiting list is again what it was.** Otherwise a change on this Mac that isn't saved
  yet would count as waiting, and the next restore would undo it. Whether something was committed is read from git, and
  not from how the run ended.
- **A Mac without a waiting list gets none before the folder is written.** Everything in its folder waits already, and a
  list of only what was taken would say that the rest doesn't.
- **What a user has to write in `kitroll.toml` first is said by the part.** A config file that isn't under `files` there
  would never be saved again, and what an app exported is of no use without the commands that import it. kitroll doesn't
  write that file. The core knows no part by name, so each part has a method for it, `needs_first`.

## The repo has to be private

kitroll asks the server the way a stranger's git would, without signing in, before the clone and before every push. Only
an answer that says to sign in first counts as private. If it can't tell, it stops: a push can't be taken back.

It doesn't use GitHub's API or `gh`, so the repo can be anywhere that has an HTTPS address.

## Every save is scanned for secrets

[gitleaks](https://github.com/gitleaks/gitleaks) looks at what is about to be committed. Once a secret is in a commit,
it stays in the history. kitroll saves nothing without gitleaks, and doesn't count a scan that failed as a clean one.

gitleaks asks git what changed, and some git settings hide that from it: with colors in every output it finds
nothing, and it skips what git calls binary. So git and gitleaks run without the user's own git settings in the clone,
but for what reaches the network. gitleaks also runs without a config that the user has in the environment: one with
only their own rules would find nothing here.

It can only scan what git has already stored. So after a save that found a secret, git keeps a copy of the file in the
clone on this Mac, in no commit, until it cleans up by itself. A push never sends it.

## Which side wins

The command says it: a save makes the folder match the Mac, and a restore makes the Mac match the folder.

| An item is | A save | A restore |
|---|---|---|
| only on this Mac | adds it | leaves it |
| different | records this Mac's value | sets the folder's value |
| only in the folder | takes it out of the folder | installs or sets it |
| waiting for a restore | leaves it | installs or sets it |
| under `skip` | takes it out of the folder, if it is there | leaves it |

There is no comparison of three versions, and nothing to merge. What a save or a restore replaces is in git's history,
or in a backup.

### What a backup has

A restore keeps what this Mac has in the place of each item, as it is. The part reads that again for the backup
(`replaced`), and doesn't take it from the look before the question:

- **A look leaves things out,** such as a value that may be private, or a Dock with a web page in it. A restore replaces
  those too.
- **A look gets old.** Somebody can edit a file while the question is open, and some apps store a change only as they
  quit, which kitroll asks for at that point.
- **Each part's backup comes right before that part starts,** and not all of them at the start: Homebrew can install for
  minutes before the settings come.
- **Without a backup, nothing is replaced.** If a part's backup fails, its items fail and wait, and the next part goes
  on. An app export is the exception: an app that can't export
  [gets its import all the same](#an-app-can-export-its-settings-itself).
- **It never gets into what is compared,** where a save would put it in the settings repo. The list before the question
  only takes the names, to say `changed` and not `new`.

### What waits

An item waits if the folder has something this Mac never got: a new Mac before its first restore, or an app that
couldn't be installed because nobody was signed in to the App Store. Without the waiting list, `waiting.json` in
kitroll's home folder, such an item looks like one that was removed from the Mac, and the next save would take it out of
the folder.

- **What may never be in the repo goes with the next save,** also if it waits: for now, only what has
  [a sign-in in an address](apps.md#what-is-saved). A restore leaves it to a person, and another Mac can't take it.
- **A restore puts everything it is about to do on the list before it starts,** and takes off what is done. So one that
  is stopped halfway leaves the rest on it. [`compare`](#taking-something-from-another-mac) does the same with what was
  chosen.
- **What needs somebody first, and kitroll can't tell whether they did it, is asked.** That is the sign-in to the App
  Store: `mas` can't say whether there is one, and without it opens a window and waits forever, also after a Cancel. So
  without a yes its apps go on the list, and the restore does the rest. `--no-confirm` is no yes: nobody may be there.
- **Without a list, everything in the folder that differs waits.** A new Mac that takes over the folder of an old one
  has none yet, so its first save can't empty that folder.
- **An item leaves the list once the Mac has it,** however it got there.
- **What `kitroll.toml` doesn't ask for never waits,** such as a config file that was taken off `files`. It is left to a
  person, in case they want it back, and the next save takes it out of the folder, also after a restore. The restore
  doesn't write it: a part reads only what is listed, so it would replace what it never saw, without a backup.
- **What a part can't tell waits too.** Homebrew doesn't list App Store apps without the program `mas`, for example, and
  says nothing about it. Those would look like removed ones. But a save doesn't put them on the list: this Mac had them.
  Once kitroll can tell again, the next save takes what the Mac has by then. On the list, they would wait for a restore,
  and that would put back what is older.

## What a part does

Apps, settings and config files are parts. Each does the same four things (`parts.py`), and the core (`compare.py`) does
the rest, without knowing any part by name:

1. **Read this Mac's items,** as a name and a value.
2. **Get items on this Mac.**
3. **Store items in a Mac's folder, and load them.**
4. **Say what is left to a person:** an item that kitroll can't set has a step, in words, with what
   [the checklist](#the-checklist-comes-from-the-parts) opens for it. It waits like any other until the Mac has it. The
   step is logged as the reason, so it never has the value in it: the screen adds that after it. The part also says what
   somebody has to do first for an item that a restore couldn't get (`to_do`), such as to close an app.

It also gives [what a restore is about to replace](#what-a-backup-has), and says why it can't tell whether this Mac has
an item, if that is so, what `kitroll.toml` needs before this Mac can [take one from
another](#taking-something-from-another-mac), which apps have to be closed before this Mac can get items, [what needs
Full Disk Access](#full-disk-access-is-said-once), and [which commands from
`kitroll.toml`](#a-command-is-shown-before-it-runs) it runs. And it names its own gaps: what it sees on the Mac and
doesn't save, so that nothing is missed quietly. A name under `skip` is left out on purpose, so it isn't one.

- **A part gets everything there is to do in one call,** and says what came of each item. Homebrew installs a whole list
  at once, so an interface for one item at a time would only fit config files and settings.
- **When one item fails, the others go on.** It stays waiting, with the reason. If a part stops with an error, what it
  didn't get to counts as failed, and the next part goes on.
- **A part that can't read this Mac is left alone** by a save and by a restore. Half of its items would look like the
  others were removed.
- **A name is logged and a value isn't,** so a part never puts one in the other.
- **A part says which items take effect only after signing out,** and the restore names them at its end. What has to
  restart, the part restarts itself, so the core knows no process.

## Full Disk Access is said once

macOS keeps the settings of some apps from other programs, unless the app that kitroll runs in has Full Disk Access.
[full-disk-access.md](full-disk-access.md) says what that is for and what else it allows.

- **It is one message in each run,** and not one for each app: the reason and what to do are the same for all of them.
  An item that waits or fails because of it has only a short reason.
- **It comes after the look at this Mac and before the question about the changes,** so that somebody can stop there,
  turn it on and start again. `add` has it before it opens the list in the editor, since what is missing there isn't
  seen.
- **In `kitroll checklist` it is a step instead,** if something waits for a restore because of it. It opens the right
  pane, and says what else the access allows. The message comes there only if nothing waits for it, such as for settings
  that a save can't read.
- **Without it, the rest goes on.** Most of a Mac needs no such access, and it is a lot to give: everything that runs in
  that app gets it too. So the message says that, and kitroll doesn't insist.
- **Each part says what needs it** (`protected`), and the core leaves out what is under `skip`. What can be read and not
  set, such as the settings for accessibility, counts only if a restore would set it.
- **kitroll never opens a file to find out.** macOS could ask on the screen whether it may, and on a Mac without one
  nobody sees that. It asks the system whether it could (`os.access`).
- **The app is the one that macOS says kitroll was started by,** in an environment variable that isn't documented. If
  there is none, or the app doesn't run, the message says "the app that kitroll runs in, such as Terminal". Over SSH
  there is no app, and the access is a switch of Remote Login.

## Homebrew installs the apps

`brew bundle` lists and installs all that Homebrew knows, and through other programs also App Store apps, editor
extensions and tools of uv and npm. kitroll keeps that list and builds nothing of its own. [apps.md](apps.md) says what
is saved.

- **Homebrew gets only what this Mac lacks,** not the whole `Brewfile`.
- **kitroll never runs `brew bundle install`.** With `HOMEBREW_BUNDLE_FORCE_INSTALL_CLEANUP` set, in the environment or
  in one of Homebrew's own `brew.env` files, that uninstalls everything its list doesn't name, and kitroll's list is
  short. `brew bundle check --install` installs the same way and never cleans up. The live test runs with that variable
  set.
- **What came of each app is read from the Mac,** by listing it again after the install. Homebrew's exit code is one for
  all of them.
- **An app that was installed by hand is saved as its cask.** The cask is looked up in Homebrew's own file of all casks,
  on the disk, since `status` doesn't use the network. The format of that file isn't documented, so a file that looks
  different is an error, and the apps are left alone.
- **An app without a cask is known by its identifier,** because its name can change from one version to the next.
- **Only `/Applications` is searched.** `~/Applications` has helpers that other apps make, and each would become a step
  that nobody has to do.
- **Apps aren't pinned.** Homebrew installs the newest version of a cask, and these apps update themselves, so a pin
  wouldn't hold.

## macOS settings come from a list

macOS can't say which settings somebody changed, and its files are full of its own state, such as window positions and
counters. So kitroll has a list of settings (`macos-settings.toml`), and saves those that somebody chose, as far as it
can tell. Nobody picks them, and `skip` leaves one out. [macos-settings.md](macos-settings.md) has all of them.

- **Only what somebody chose is saved.** Otherwise a Mac gets what another one's macOS picked for itself, such as for
  the size of its display, and a save shows changes that nobody made. The list says for each setting how to tell:

  | On the list | What it means | What is saved |
  |---|---|---|
  | `default = 5`, or several, as in `[64.0, 52.0]` | what macOS has if nobody chose a value | any other value |
  | `default = []` | macOS leaves it unset until somebody chooses one | any value |
  | `default = "Apple's own"` | it holds several things, some of them from macOS | what isn't from Apple's files |
  | not there | macOS may set it by itself, and nothing shows who did | nothing, and the page says why |

  Which of these holds comes from Apple's own code and files, or from its documentation, never from a guess. The live
  test checks it on a Mac that nobody has set up, so it fails when a new macOS sets one more by itself.
- **The price is a choice that looks like a default.** If macOS has more than one, choosing the other one isn't saved,
  such as turning off Quick Note in the corner where some versions put it. Saving too little is better here than saving
  what nobody chose: a person sees that a setting is missing, and not that one is wrong.
- **A setting at its default is as if it weren't there.** So a restore doesn't set one back to its default that only
  this Mac changed. It lists it, as for every item that only this Mac has.
- **A value counts and not its type.** macOS takes 1, 1.0, true and the text YES for each other, and different programs
  write different ones. What is saved has the type that the list says.
- **Each shortcut, input source, modifier key and profile is an item of its own.** macOS only replaces such a setting as
  a whole. With one item for all of it, a Mac with one more of its own would differ forever, or lose it. So a restore
  puts the items in what the Mac has. The Dock's apps are one item, since their order counts, and so are its folders and
  every list of texts.
- **What Apple starts with comes from Apple's files on the same Mac,** and not from a copy in kitroll, which would be
  wrong with the next macOS (`nested.py`). If the files aren't as kitroll knows them, the setting waits.
- **A restored Dock never looks untouched.** An untouched one is told by its numbers, which follow each other. So
  kitroll numbers the apps it sets in steps of two, or the next save could take them out of the folder.
- **`~` stands for the home folder only where a setting holds a path,** which the list says with the type `path`. In any
  other text it can be part of a name, or what a key types, and a restore would put a folder there without a word.
- **`data/` has one file for each setting, and not one for each profile.** So no file is named after a profile, where a
  slash, or two names that differ only in case, would need rules. It is written with `plutil`, which sorts it and keeps
  the control characters in Terminal's keys. Python can't read or write those in XML.
- **What kitroll can't read waits,** as for every part: a domain that macOS protects or that `defaults` can't export, or
  a value that makes no sense. The other settings go on, and `status` names it.
- **A restore never restarts an app that somebody works in,** also if a setting shows only after that. The list names
  the process for each setting, and a test keeps it to those that macOS starts again by itself.
- **A setting that isn't on the list** can be in a folder that a newer kitroll wrote. It waits, and the step for a
  person is to update kitroll.

## The settings of apps go by rules

An app's settings are where macOS has a place for them, by the app's identifier. kitroll reads what is there for every
app that isn't Apple's, and leaves out what somebody didn't choose or what may be private. It knows no app by name, so
support for one more never needs a new kitroll, and a test keeps it that way. [app-settings.md](app-settings.md) has the
rules, and what they get wrong.

- **Rules and not a list,** because nobody can keep one for every app. The rules (`app_rules.py`) see the name and the
  value of a setting. What they leave out is in the log by its name, with the reason, so that a wrong one can be found.
- **If the rules can't tell whether something is private, it is left out.** A missing setting is set again by hand, and
  a secret in a git repo stays in its history.
- **A default that an app wrote itself is saved.** Nothing shows who wrote a value, and leaving out all that could be a
  default would leave out what somebody chose.
- **A setting without a name that can be shown is left out.** Nobody could put it under `skip`, or see in a list what it
  is.
- **An app whose identifier isn't one is left alone.** It becomes the name of a file in the repo and a domain for
  `defaults`, and an app can write anything there, such as a path. `status` names it.
- **An app that can't be read doesn't stop the others,** other than a part that can't read this Mac. Its settings wait
  and `status` names it, so nothing looks like it was removed.
- **An app without a setting is named too,** by `status`, or somebody would find out only on the next Mac. Where to look
  comes from what Homebrew's cask removes with the app, since kitroll knows no app's folders. Nothing in those places is
  saved without being listed: next to the settings there can be a database, a license or a sign-in.
- **`~` stands for the home folder in every value,** other than in macOS's settings, where a list says which ones hold a
  path. Here nothing says so, and an app that gets a folder of another account doesn't find it. Only the shortcuts for
  menu items are left as they are, since `~` is the Option key there.
- **kitroll never quits or starts an app.** That is up to whoever uses it. The app can have unsaved work, or be the VPN
  or the remote desktop server that the connection to the Mac goes through.
- **The settings of an app that runs wait.** It has its own in memory, and many apps write all of them as they quit.
  That would undo what was set, and the next save would take the old values for a change.
- **A restore looks twice for what runs** (`running.py`): before the question, to name the apps to close, and right
  before it sets the settings of each app. So somebody can close one and then say yes, and one that its installer has
  just started is left alone. If kitroll can't tell what runs, it sets no app's settings.
- **A save doesn't look.** It takes what each app has stored so far. What one stores only as it quits is in the next
  save.

## An app can export its settings itself

What only the app can read, such as a database, is saved with two commands that the user puts in `kitroll.toml`: one has
the app export its settings to a file, and the other one has it import them. So support for such an app needs no change
to kitroll either. [app-settings.md](app-settings.md#a-pair-of-commands) has the details.

- **The file is saved whole, as it is.** kitroll can't know its format, so the rules for what is left out don't apply to
  it. gitleaks scans it, and the user is told to look at it first.
- **A command gets a path in a folder that is thrown away,** and never one in the settings repo. A command that goes
  wrong can't change what is saved, and git never sees half a file.
- **A command runs only while kitroll looks at the Mac or restores.** So an app whose export differs from what is saved
  is a change like any other, and `status` can show it.
- **One that fails is about its own app.** The others go on, what was saved stays, and the reason says what a person can
  do, such as import the file by hand.
- **An import also runs if the export failed on this Mac.** An app that was never opened may have nothing to export, and
  that is the Mac that needs the import. It can't be undone from a backup then.
- **An import counts only if the app exports something else after it.** BetterTouchTool asks on the screen whether to
  import, and without an answer its command ends with 0 and imports nothing. Taken for done, the next save would put
  what the app still has in place of what was saved. A check in kitroll means that no command has to do it itself.
- **That check compares with the export before the import, and not with what was saved.** An app may write a file that
  it imported a little differently. The price is a second restore for an app whose export has something of its own Mac
  in it: the app has all of it already, so nothing changes, and it counts as failed. The command can take that out.
- **Each command has a minute, and no terminal.** macOS can ask on the screen whether one app may control another, and
  on a Mac without one nobody sees that. So the error after a minute says that this can be it.
- **Only what a command printed as an error is shown,** and never logged. On standard output there can be a part of the
  file.
- **An export with a date in it differs each time,** and kitroll does nothing about that. Exporting twice to see what
  changes by itself would miss a date without the time, take twice as long, and need the file's format to take it out.
  The command can take it out in one line.
- **An app has one way and never both.** With commands, its settings that go by rules count as under `skip`. Otherwise
  a restore would set what an earlier save has of them and then import over it, each time again, since kitroll doesn't
  read them any more.
- **It is a part of its own,** next to the settings that go by rules. They have nothing in common but the app: one has
  hundreds of values and rules for them, and the other has one file that kitroll knows nothing about.

## A command is shown before it runs

A command in `kitroll.toml` can do anything that the user can, and that file can come from another Mac, or from GitHub.
So kitroll runs one only after it has shown it on the same Mac, and the user approved it. Everything else that it runs
is its own, but for what Homebrew installs:

- **A `Brewfile` can't run a command.** It is Ruby, so a line in it could be any code, and Homebrew runs that already
  when it reads the file. kitroll gives Homebrew only lines of the form that `brew bundle dump` writes, with plain
  values. Any other line is a step for a person, as a setting is that kitroll doesn't know: it stays in the repo, and
  the rest goes on. An error would stop every command because of one line, and without the line a save would take it out
  of the repo.
- **An app or a tap is code of its own,** and an approval of commands doesn't cover it. A cask, a formula or a package
  can run what it wants when it is installed, and a tap is somebody's own code for Homebrew. So whoever can change the
  settings repo can have a Mac install something that does harm. What a restore installs is in its list, with what
  Homebrew is told about it, such as the address of a tap and that it is trusted. With `--no-confirm` nobody is asked.

About the commands in `kitroll.toml`:

- **What was approved is a file of this Mac's,** `~/.kitroll/approved.json`, and never in the settings repo. Otherwise
  whoever can change the commands there could approve them too.
- **It has a hash of the commands of each item,** both together. So a change to one of them shows both again: what
  `restore` does depends on what `save` wrote.
- **The question comes before kitroll looks at the Mac,** since that runs the first of the two already.
- **A no isn't remembered.** The commands are in `kitroll.toml` because somebody wants them, and the list says what
  waits. `skip` is the place for a no that stays.
- **Without somebody to ask, it is a no, and not an error.** A script that saves a Mac would otherwise stop because of
  one app.
- **`--no-confirm` isn't an approval.** It is about the list of changes, and stands in scripts that nobody watches. A
  command that somebody changed on GitHub would run with the next one of them. So an approval without a terminal has an
  option of its own, `--approve-commands`, which says what it does.
- **Only `save` and `restore` approve.** They are what runs a pair for its
  purpose, and whoever starts them expects a question. The other commands run only what was approved.
- **An approval counts until a command changes.** One for each run would have to stand in every script, and then it says
  no more than `--no-confirm`.
- **With `--approve-commands` they are shown too,** also with `--quiet`. That is the line about it that a log of a
  script has.
- **Characters that can't be seen are written out.** Otherwise a command could hide a part of itself from whoever reads
  it.
- **The core shows the commands and asks,** and a part only says which it runs (`commands`), and runs none that wasn't
  approved (`approved.py`). So a command that changes between the question and the run doesn't run either.

## Two parts share settings.toml

macOS's own settings and those of other apps are the same kind of thing: names and values in a domain. So a Mac's folder
has one file for both, and somebody who looks for an app's settings doesn't have to know which part of kitroll saved
them. They are two parts all the same, because kitroll has a list for macOS's settings and can't have one for every app.
[settings-repo.md](settings-repo.md#the-files-kitroll-writes) has the format.

- **The name of a table says whose it is.** Apple's domains are `NSGlobalDomain` and what starts with `com.apple.`, and
  every other one is an app's identifier. Nothing in the file has to say it, and the rule is in one place in the code
  (`saved_settings.py`).
- **Each part loads and stores only its own tables and files.** What the other one has stays as it is, to the letter. So
  a save of one app can't change a macOS setting, and what a newer kitroll wrote for the other part isn't lost.
- **A setting of Apple's that isn't on the list is still one that kitroll doesn't know,** and waits for an update. For
  an app's there is no list, so none is unknown.
- **An app has one file in `data/`,** and not one for each setting, as macOS's have. Those have names from kitroll's
  list. An app can give a setting any name, also one with a slash in it, which can't be the name of a file.

## What needs an administrator is left to a person

Power, Remote Login, Screen Sharing and the firewall can be read without a password, but not set. They are saved by the
same rules as the [settings on the list](#macos-settings-come-from-a-list), and where a Mac differs, each is a step for
a person. They matter most on a Mac without a screen, which nobody can reach if sharing is off or it sleeps.
[settings-repo.md](settings-repo.md#settings-that-need-an-administrator) lists them, with their defaults.

- **kitroll doesn't set them,** also not with `sudo`. They are few and set once, and a wrong one can lock you out of a
  Mac that you can't sit at.
- **Output that looks different from what kitroll knows is an error.** These programs print text for people, which a new
  macOS can change. A setting that was taken for off would be taken out of the folder.
- **FileVault and the Mac's name aren't saved.** macOS can turn FileVault on by itself during setup, and it makes up a
  name. Nothing shows who set either, and telling a chosen name from a made-up one would be a guess.
- **The defaults for power are a table in the code,** from Apple's published source. macOS gives them only through a
  private function, and its own file has every power setting once one of them was changed.
- **A default that somebody writes in the folder is left out.** A Mac at its default has no such item, so the step would
  never go away.
- **Only the power settings that System Settings has too are saved.** The defaults of the others depend on the model, so
  on another Mac each would be a step that nobody should do.
- **A service that launchd doesn't list is off.** It lists Remote Login and Screen Sharing only once somebody has turned
  them on or off.

## What apps were allowed comes from macOS's record

macOS has a record of what each app may do, `TCC.db`, and a program for system extensions, `systemextensionsctl`. The
part `permissions.py` reads both, and each item is a step for a person. What is saved, and in which tables, is in
[settings-repo.md](settings-repo.md#what-apps-were-allowed).

- **kitroll never changes the record.** macOS lets only a person allow something, and a tool that could get around that
  is what the record protects from. It is opened read-only, and never copied.
- **A later macOS may close it.** Apple's
  [notes for macOS 27.0](https://developer.apple.com/documentation/macos-release-notes/macos-27-release-notes)
  say that apps can no longer access it directly. On 27.2.1, Terminal and SSH can still read it with Full Disk Access.
- **An entry counts if it is allowed, and is for an app that is here and isn't Apple's.** The record also has what was
  refused, what programs without an app were allowed, and entries that System Settings doesn't show. Those seem to be of
  apps that are gone, though nothing that Apple documents says so. A step for one would be about something that isn't
  there. The log names each that was allowed and isn't saved, with the reason.
- **Whether an app is here goes by the same list as its settings:** the apps in `/Applications`. So nothing is saved of
  an app that kitroll saves nothing else of.
- **Only four permissions are read:** those that somebody has to turn on in System Settings. For others, such as the
  camera, the app asks on the screen, and the answer there is enough.
- **The kind of an extension is saved,** though the identifier would be enough to know it. Each kind has its own list in
  System Settings, and a Mac that doesn't have the extension yet can't say which one it belongs in. A kind that kitroll
  doesn't know is an error.
- **What looks different from what kitroll knows is an error too,** or waits, such as a new state of an extension.
  Neither the record nor what the program prints is documented. If it was taken for "nothing is allowed", a save would
  take everything out of the folder.
- **Without Full Disk Access the permissions stay as they are.** They are read together or not at all, so they have one
  name for all of them, `permission`, in the message and under `skip`. The extensions go on.

## The checklist comes from the parts

What only a person can do takes minutes with a list, and a search through System Settings without one. `kitroll
checklist` makes that list (`checklist.py`) from the steps that the parts give their items and what waits for a restore.
The user's own steps come after those. [checklist.md](checklist.md) says what is on it.

- **A step has what to do, the rest of the sentence, and the place that it opens** (`Step` in `parts.py`). A new kind of
  step needs no change to the core.
- **Items that open the same place are one step,** so nobody opens a pane twice. The place counts with what is after the
  `?` in its address: Remote Login and Screen Sharing are in one pane, and each has its own address there. Items that
  open nothing are one step if they have the same thing to do.
- **A place can have something to do before the next step** (`Place.then`). macOS opens nothing while a sheet is open in
  System Settings, and `open` still ends with 0. So kitroll can't tell, and the step has to say to close it.
- **The order is that of the parts.** Apps come before settings there already, and a later step can need an app. In a
  part, what the next restore needs comes first.
- **The next restore is one step,** right after the last part of which something waits. A step of a later part can need
  what it gets. Only what a restore can get counts for it: one that failed and that somebody has to do by hand would
  fail again.
- **It compares this Mac with its folder each time.** So a step is gone as soon as somebody has done it. The waiting
  list only adds why something waits. If kitroll can't tell whether a person has done a step, that stays on the list: a
  step too many costs a moment, and a missing one is found out much later. For a restore it is the other way around,
  since one could put back [what is older](#what-waits).
- **A part goes by what is so now, if it can.** An app to close is one that runs now, not one that ran in the last
  restore. Only a failed import goes by the reason on the waiting list, since nothing on the Mac shows it. The part
  knows it by the sentence that it ends such a reason with itself, so the list needs no field for it.
- **`restore` and `compare --take` end with one line,** which says how many steps there are. The steps themselves would
  be the same text twice, and they need somebody who goes through them. So the value to set is in the checklist and in
  `status`, and not in what a restore prints.
  - **There is no line if the only step is another restore.** The restore has just listed what waits for that.
  - **The user's own steps are no reason for it.** kitroll can't tell whether they are done, so every restore would say
    it for good. Only the line on a Mac that was just set up counts them, since none of them is done there yet.
  - **It costs no second look at the Mac.** The restore knows what came of each item, and a look runs an app's own
    export once more.
- **No answer is remembered.** The list is used about once for each Mac, and that isn't worth a file.
- **Return opens the place and goes on.** The next question waits while somebody is in System Settings, so there is
  nothing to press in between.
- **Nothing opens by itself, and an address from `kitroll.toml` only if it is a web page.** macOS's `open` starts apps
  and files too, and that file can come from another Mac or from GitHub. The page is on the screen before the question,
  with what can't be seen written out. `open -u` takes only an address, so a file by the same name doesn't count.
- **It asks only if its output is on a terminal too.** Otherwise somebody would answer a question about a step that is
  in a file.
- **It takes no lock,** as `status` doesn't: it changes nothing, and it can be open for as long as a download takes.
- **The user's own steps are never logged.** They are free text, and can be about anything.
