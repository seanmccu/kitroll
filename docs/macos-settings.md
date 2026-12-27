# macOS settings

Which of macOS's own settings kitroll saves, and when they take effect after a restore. A change to the list changes
this page in the same pull request.

## What is saved

Only what somebody chose, as far as kitroll can tell. You don't pick the settings: kitroll has a list of them, and saves
each one on it that was changed on this Mac. macOS doesn't note who set a value, so kitroll goes by the default:

- **It has a default,** and this Mac has another value. If macOS has more than one, such as an older and a newer, none
  of them is saved.
- **It is "not set"** in the tables below: macOS has no value until somebody chooses one, so any value is saved.
- **It has "Apple's own",** which is for a setting that holds several things, such as Terminal's profiles. macOS puts
  things in it by itself, and [what isn't from Apple](#settings-that-hold-several-things) is saved.

What you chose while setting up the Mac counts as well. So the languages, the region and the input sources are saved on
every Mac.

If you choose the value that is a default, kitroll can't tell that from a Mac that nobody changed, and doesn't save it.
What macOS may set by itself in a way that looks like your choice is [not on the list](#left-off-the-list).

They are in `settings.toml` and `data/`, in this Mac's folder in the
[settings repo](settings-repo.md#the-files-kitroll-writes).

- **The name of a setting** is `setting`, its domain and its own name, such as `setting com.apple.dock tilesize`. A
  domain is what macOS calls the settings that belong together, and `NSGlobalDomain` has those that all apps share.
- **To leave one out,** add its name to `skip` in [`kitroll.toml`](settings-repo.md#kitrolltoml).
  `setting com.apple.dock` leaves out all of a domain.
- **`currentHost` in front of a domain** means that macOS keeps the setting apart for this one Mac, as with
  `defaults -currentHost`. kitroll saves and restores it like the others.
- **A folder in your home folder** is saved with `~` in place of its path, so it works on a Mac where your account has
  another name. kitroll doesn't make the folder.
- **Dark is saved only if you chose it.** On Auto, macOS turns it on and off by itself, so only Auto is saved. With
  Dark, `settings.toml` also says that Auto is off.
- **macOS protects some domains,** such as TextEdit's. To read those, the app that kitroll runs in needs
  [Full Disk Access](full-disk-access.md). The settings for accessibility can be read without it, but not changed.

## Settings that hold several things

Keyboard shortcuts, input sources, modifier keys and Terminal's profiles are saved one by one, each with a name of its
own, such as `setting com.apple.Terminal Window Settings My Profile`. A restore adds them to what the Mac has, or
replaces the one with the same name. The others that are there stay. The Dock's apps are one setting, since their order
counts, and so are the folders on its right side. A list of texts, such as your languages, is one setting too.

What macOS starts with is in Apple's own files on each Mac, and kitroll compares with those. If a new macOS has them
elsewhere or in another form, kitroll saves nothing of that setting. `kitroll status` names it then, and what is saved
already stays.

### The Dock's apps

- **All of them are saved once you changed anything:** added, removed or moved an app. The Dock numbers its apps as it
  makes them, so on a Mac where nobody did, the numbers follow each other. What an update of macOS adds or replaces, by
  Apple's own list for that, doesn't count as a change.
- **A space between apps** is saved with the name that the Dock has for it, such as `small-spacer-tile`.
- **An app that isn't installed is left out,** since the Dock would show a question mark. The restore names it, and the
  setting waits. Install the app and restore again, and it goes in its place. Until then, a save doesn't change the
  list.

### The Dock's right side

- **The folders and files there are saved in their order,** unless it has only Downloads, as on a new Mac.
- **How a folder shows isn't saved,** for example as a fan or a grid, and how it is sorted. One that the Mac has already
  keeps that, and a new one starts as the Dock shows a new folder.
- **A folder that isn't on the Mac is left out,** and the setting waits, as with an app. Make the folder and restore
  again.
- **A link to a web page can't be saved.** With one there, `kitroll status` names the setting, and none of it is saved.

### Keyboard shortcuts

- **Those of macOS** are the ones in System Settings > Keyboard > Keyboard Shortcuts, such as for Mission Control and
  screenshots. One is saved if it is on, off or on other keys than macOS starts with. Its name is Apple's number for it:
  32 is Mission Control, and 118 to 133 switch to a desktop. A few have a second number, for the same keys with Shift or
  Option.
- **Those for a menu item in all apps** (App Shortcuts > All Applications) are saved as you made them, since macOS has
  none. The name has the title of the item, with `->` between menus.
- **Those for one app** are saved [with its settings](app-settings.md#the-automatic-way), unless it is one of Apple's:
  those aren't saved.

### Input sources and modifier keys

- **Every keyboard and input method that is on is saved,** by the name that macOS has for it, such as `German`. What
  macOS adds by itself, such as the one for emoji, isn't.
- **A restore adds input sources and takes none away.** So the order can differ, and a Mac that was set up with another
  keyboard has both.
- **Modifier keys are saved for each keyboard,** such as Caps Lock as Control. macOS tells keyboards apart by the
  numbers of their maker and model, so another Mac has them once the same model is connected. A key has Apple's number:
  30064771129 is Caps Lock.

### Terminal's profiles

- **Every profile that isn't Apple's is saved,** and one of Apple's if it is the default and you changed it. Then its
  name is saved as the default too. kitroll compares it with the one that comes with Terminal. If an update of macOS
  changes that one, a Mac that still has the older one looks changed too.
- **Open Terminal again after a restore.** It reads its profiles only when it opens, and kitroll never restarts it.
  Don't change a profile in Terminal's settings before that: Terminal then writes all of them as it had them, and what
  the restore set is gone. `kitroll status` shows that, and another restore sets it again.
- **The command that a profile runs is saved with `~`** if it starts with a path in the home folder. Everything else in
  a profile is saved as it is, such as a key that types `~` or a path.
- **A background picture isn't saved.** Terminal only keeps where it is on this Mac's disk. A restore leaves the picture
  that a profile has.

## When a setting takes effect

A restore sets everything first, and then restarts the processes that need it, once each. macOS starts them again by
itself.

- **Only these are restarted,** and only for a setting that changed: Dock, Finder, ControlCenter, SystemUIServer and
  WindowManager. A restart of Finder stops a copy that it is making, so wait with the restore until that is done.
- **No other app is restarted,** since it could have unsaved work, and kitroll itself often runs in Terminal. An app has
  the setting once you open it again. Those of an app that isn't Apple's are set only
  [while it is closed](app-settings.md#close-your-apps-first).
- **Some need you to sign out and in again.** A restore names them at its end.

## Left off the list

macOS may set these by itself, and nothing shows whether somebody chose the value. Set them by hand on a new Mac.

- **What the Globe key does** (`com.apple.HIToolbox`, `AppleFnUsageType`). macOS writes it when the shortcut for
  Dictation changes. As long as it isn't set, macOS goes by the keyboard and its input sources, so there is no default
  to compare with.
- **Keyboard shortcuts that aren't in Apple's table,** such as those for Siri and Dictation, and mouse buttons for
  Mission Control. Nothing says what macOS starts with.
- **Look up with a tap of three fingers** (`TrackpadThreeFingerTapGesture`). It is on by default for some trackpads and
  off for others, so nothing shows a choice.
- **Turning the shortcuts for the input source on or off.** macOS does that itself when you add an input source. Other
  keys for them are saved.
- **Other profiles of Apple's in Terminal that you changed.** Only the default one is saved. To keep another one, make a
  copy of it in Terminal: that has a name of its own.
- **Text Input in the menu bar** (`com.apple.TextInputMenu`, `visible`). macOS writes it by itself, by the number of
  input sources.
- **The language that macOS checks spelling in** (`NSPreferredSpellServerLanguage`). macOS changes it when your
  languages change.
- **Live Activities from an iPhone** (`com.apple.controlcenter`, `RemoteLiveActivitiesEnabled`). The menu bar's own
  program writes it, and nothing shows its default.
- **Captions for videos** (`com.apple.mediaaccessibility`, `MACaptionDisplayType`). An app that plays a video can set it
  too, when you turn on its subtitles.
- **The warning before removing something from iCloud Drive** (`com.apple.finder`,
  `FXEnableRemoveFromICloudDriveWarning`). Finder took it out again when it started, on a Mac without iCloud Drive. A
  restore would set it each time.
- **Whether alerts play on the selected sound device** (`currentHost com.apple.soundpref`, `AlertsUseMainDevice`). The
  Sound settings turn it off by themselves when alerts and other sound go to different devices, and a Bluetooth device
  can turn it on.
- **Suggesting Genmoji** (`com.apple.EmojiPreferences`, `GenmojiSuggestions`). It comes with Apple Intelligence, and
  macOS's setup may set it too.
- **Text size for each app** (`com.apple.universalaccess`, `FontSizeCategory`). macOS fills it when it looks for apps.
- **Background sounds.** The setting says whether they play now.
- **The columns of Finder's list view.** Finder stores which ones show together with the widths that the window happened
  to have, for every column.
- **The options of Finder's column view.** Finder writes them all at once, and nothing shows what it starts with.
- **The background of Finder's icon view.** A picture is stored as a place on this Mac's disk.
- **How the windows for opening and saving a file look,** and the size of Finder's windows. macOS writes those by
  itself.

These are left off for another reason. What kitroll can't save at all is under
[every pane](#every-pane-of-system-settings).

- **Text replacements, the names of Finder's tags and deleting verification codes after use** come from iCloud.
- **Color filters, inverted colors, display contrast, mono audio and Mouse Keys itself** have a value in
  `com.apple.universalaccess` that is only a copy. The real one is in the display, the sound device or the driver of the
  keyboard, and nothing was found that sets it from the copy.
- **VoiceOver, Switch Control, Dwell, head pointer, Live Captions, name recognition, Accessibility Reader,** and how the
  Accessibility Keyboard, Full Keyboard Access, Hover Text and captions look. Each is many settings that hang together,
  and some hold data that only macOS can read. Whether the Accessibility Keyboard, Full Keyboard Access and Hover Text
  are on is saved.
- **What hardly anybody changes, or only an old Mac has:** the actions for CDs and DVDs, the Touch Bar, Sidecar's
  sidebar, announcing the time, the style of a photo screen saver, the Script menu, Services, Finder's toolbar, and
  Terminal's window groups and encodings.

## Every pane of System Settings

With the names of macOS 27, in about the order of its sidebar. The reasons in the last column:

- **Administrator:** only an administrator can change it. The few of those that kitroll reads and leaves to you are in
  [the settings repo's page](settings-repo.md#settings-that-need-an-administrator).
- **Protected:** macOS keeps it out of the reach of other programs. What kitroll reads of it with Full Disk Access, and
  leaves to you, is in [the settings repo's page](settings-repo.md#what-apps-were-allowed) too.
- **Account:** it is in iCloud or with the account, and comes with signing in.
- **This Mac:** it belongs to the hardware, or to a device that is connected.
- **Not found:** we didn't find where macOS keeps it, so whether it can be saved isn't checked.

| Pane | What is saved | What isn't, and why |
|---|---|---|
| Apple Account, iCloud and Family | nothing | account |
| Wi-Fi | nothing | on or off, and the known networks: administrator |
| Bluetooth | nothing | on or off: administrator. Devices: this Mac |
| Network | the firewall, for you to set | services, DNS, proxies and the firewall's other options: administrator |
| VPN | nothing | administrator |
| Battery, or Energy on a desktop | the power settings, for you to set | charging: this Mac |
| General > About | nothing | the Mac's name: [nothing shows whether you chose it](settings-repo.md#settings-that-need-an-administrator) |
| General > Software Update | nothing | administrator. Beta updates: account |
| General > Storage | nothing of its own | emptying the Trash by itself is Finder's setting, and saved there |
| General > AppleCare & Warranty | nothing | only information |
| General > AirDrop & Continuity | AirDrop, Handoff, AirPlay Receiver | who can use AirPlay to this Mac: partly administrator. iPhone widgets and iPhone Mirroring: not found |
| General > AutoFill & Passwords | nothing | which apps fill in passwords: protected. On or off: not found. Deleting codes after use: [left off](#left-off-the-list) |
| General > Date & Time | 24-hour time | time zone, time server and setting them automatically: administrator |
| General > Language & Region | languages, region, formats, units, sort order, Live Text | a language for one app: it is with that app. Translation languages: not found |
| General > Login Items & Extensions | system extensions that you approved, for you to approve | login items and what runs in the background: protected. Other extensions: administrator, or in a database of macOS |
| General > Sharing | Bluetooth Sharing. Screen Sharing and Remote Login, for you to set | the other services: administrator. Media Sharing: not checked |
| General > Startup Disk | nothing | administrator |
| General > Time Machine | nothing | administrator |
| General > Device Management | nothing | administrator |
| General > Transfer or Reset | nothing | only actions |
| Accessibility | display, zoom, pointer, keyboard and spoken feedback, [as listed](#comappleuniversalaccess) | VoiceOver, Switch Control and others: [left off](#left-off-the-list). Voice Control, Personal Voice and Vocal Shortcuts: account. Menu bar size and motion cues: not found |
| Appearance | all of it | |
| Desktop & Dock | the Dock with its apps and folders, windows, Stage Manager, Mission Control, hot corners | the widgets themselves: in a database of macOS. The default web browser: macOS asks before a change |
| Displays | sharing the pointer and keyboard with nearby devices | resolution, arrangement, color, brightness and True Tone: this Mac. Night Shift: administrator |
| Menu Bar | the clock, hiding, the background, how the battery and the user menu look | which items show and their order: protected. Control Center's layout: not checked |
| Siri (Apple Intelligence & Siri on macOS 26) | nothing | it needs a consent or an account on each Mac |
| Spotlight | results and kinds of files that it hides | folders that aren't searched: administrator. Results from the clipboard and Quick Keys: not found |
| Wallpaper | when the screen saver starts | the wallpaper and the screen saver: macOS keeps them in a file of its own, for each display and Space |
| Notifications | nothing | protected |
| Sound | alert sound and volume, sound effects | devices and their volume: this Mac. The sound at startup: administrator |
| Focus | nothing | protected, and iCloud shares it |
| Screen Time | nothing | in a database of macOS with its own passcode, and iCloud shares it |
| Lock Screen | when the screen saver starts, Live Activities. When the display turns off, for you to set | asking for the password: needs the password. What the login window shows: administrator |
| Privacy & Security | Apple's personalized ads, the screen saver when a smart card is removed. What apps may do under Accessibility, Full Disk Access, Input Monitoring and Screen & System Audio Recording, for you to allow | what else each app may use: protected. Location Services, FileVault, Lockdown Mode, analytics and which apps may open: administrator |
| Touch ID & Password | nothing | fingerprints and Apple Watch: protected. The password: administrator |
| Users & Groups | nothing | administrator |
| Internet Accounts | nothing | account |
| Game Center | nothing | account |
| Wallet & Apple Pay | nothing | account |
| Keyboard | key repeat, [shortcuts, input sources, modifier keys](#settings-that-hold-several-things), corrections, smart quotes | the Globe key and a few more: [left off](#left-off-the-list). Dictation needs a consent on each Mac. Brightness: this Mac |
| Mouse | speed, clicks and gestures, also of a Magic Mouse | the buttons of a Mighty Mouse: this Mac |
| Trackpad | speed, clicks and gestures | look up with three fingers: [left off](#left-off-the-list). The gesture for Apps: not found |
| Headphones and Game Controllers, with one connected | nothing | this Mac |
| Printers & Scanners | nothing | administrator. The default printer and paper size: not checked |
| CDs & DVDs, with a drive | nothing | hardly anybody changes it |
| Classroom and Class Progress, on a school's Mac | nothing | in a database of macOS |

Not in System Settings, but saved too: Finder, Terminal, screenshots and TextEdit's format for new documents. Safari's
settings aren't: they are few, and Apple's files have no list of their defaults to compare with.

## The list

A name with a `/` in it, such as `DesktopViewSettings/GroupBy`, is a setting inside another one. A restore changes only
that, and leaves what else macOS keeps there.

### `NSGlobalDomain`

What all apps share: the appearance, windows, the keyboard and the pointer.

| Setting | What it is | Default | Takes effect |
|---|---|---|---|
| `AppleInterfaceStyle` | appearance: Dark. Light has no value | not set | after signing out |
| `AppleInterfaceStyleSwitchesAutomatically` | appearance: Auto | `false` | after signing out |
| `AppleAccentColor` | accent color: -1 graphite, 0 red to 6 pink | not set | after signing out |
| `AppleHighlightColor` | text highlight color | not set | after signing out |
| `NSGlassTintAmount` | Liquid Glass, from clear to tinted | `0.5` | after signing out |
| `AppleReduceDesktopTinting` | windows aren't tinted with the wallpaper color | `false` | when an app is opened again |
| `AppleShowScrollBars` | show scroll bars: Automatic, WhenScrolling or Always | `Automatic` | when an app is opened again |
| `AppleScrollerPagingBehavior` | a click in the scroll bar jumps to that spot | `false` | when an app is opened again |
| `AppleShowAllExtensions` | show all filename extensions | `false` | Finder restarts |
| `NSTableViewDefaultSizeMode` | sidebar icon size: 1 small, 2 medium, 3 large | `2` | when an app is opened again |
| `AppleWindowTabbingMode` | prefer tabs when opening documents: always, fullscreen or manual | `fullscreen` | when an app is opened again |
| `AppleActionOnDoubleClick` | double-click a title bar to: Maximize (zoom), Fill, Minimize or None | `Maximize` | when an app is opened again |
| `AppleMiniaturizeOnDoubleClick` | double-click a title bar to minimize | `false` | when an app is opened again |
| `NSQuitAlwaysKeepsWindows` | keep windows when quitting an app | `false` | when an app is opened again |
| `NSCloseAlwaysConfirmsChanges` | ask to keep changes when closing documents | `false` | when an app is opened again |
| `NSDocumentSaveNewDocumentsToCloud` | save new documents to iCloud | `true` | when an app is opened again |
| `_HIHideMenuBar` | hide the menu bar on the desktop | `false` | after signing out |
| `AppleMenuBarVisibleInFullscreen` | show the menu bar in full screen | `false` | after signing out |
| `AppleSpacesSwitchOnActivate` | switch to a Space with the app's windows | `true` | Dock restarts |
| `AppleICUForce24HourTime` | 24-hour time | not set | when an app is opened again |
| `AppleKeyboardUIMode` | keyboard navigation with Tab: 0 off, 2 on | `0` | when an app is opened again |
| `KeyRepeat` | key repeat rate: 2 is fast, 120 slow | `5` | after signing out |
| `InitialKeyRepeat` | delay until a key repeats: 15 is short, 120 long | `30` | after signing out |
| `ApplePressAndHoldEnabled` | hold a key for accented letters, rather than repeat it | `true` | when an app is opened again |
| `NSAutomaticSpellingCorrectionEnabled` | correct spelling automatically | `true` | when an app is opened again |
| `WebAutomaticSpellingCorrectionEnabled` | correct spelling automatically, in web views | `true` | when an app is opened again |
| `NSAutomaticCapitalizationEnabled` | capitalize words automatically | `true` | when an app is opened again |
| `NSAutomaticPeriodSubstitutionEnabled` | add a period with a double space | `true` | when an app is opened again |
| `NSAutomaticQuoteSubstitutionEnabled` | smart quotes | `true` | when an app is opened again |
| `NSAutomaticDashSubstitutionEnabled` | smart dashes | `true` | when an app is opened again |
| `NSAutomaticInlinePredictionEnabled` | show inline predictive text | `true` | when an app is opened again |
| `com.apple.swipescrolldirection` | natural scrolling | `true` | after signing out |
| `com.apple.mouse.scaling` | mouse tracking speed | `0.6875` | after signing out |
| `com.apple.trackpad.scaling` | trackpad tracking speed | `0.6875` | after signing out |
| `com.apple.scrollwheel.scaling` | mouse scrolling speed | `0.3125` | after signing out |
| `com.apple.trackpad.forceClick` | Force Click and haptic feedback | `true` | after signing out |
| `AppleEnableSwipeNavigateWithScrolls` | swipe between pages with two fingers on a trackpad | `true` | when an app is opened again |
| `AppleEnableMouseSwipeNavigateWithScrolls` | swipe between pages with one finger on a Magic Mouse | `false` | when an app is opened again |
| `com.apple.mouse.linear` | no pointer acceleration for a mouse | `false` | after signing out |
| `com.apple.mouse.doubleClickThreshold` | double-click speed, in seconds | not set | after signing out |
| `com.apple.springing.enabled` | spring-loading: folders open when something is dragged onto them | `true` | Finder restarts |
| `com.apple.springing.delay` | spring-loading speed, in seconds | `0.5` | Finder restarts |
| `com.apple.keyboard.fnState` | F1, F2 and so on are standard function keys | `false` | after signing out |
| `com.apple.sound.beep.volume` | alert volume: 1 is the loudest | `1` | after signing out |
| `NSUserKeyEquivalents` | keyboard shortcuts for menu items, in all apps | not set | when an app is opened again |
| `userMenuExtraStyle` | the user menu shows: 0 the name, 1 the account name, 2 an icon | `2` | ControlCenter restarts |
| `SLSMenuBarUseBlurredAppearance` | show the menu bar background | `false` | after signing out |
| `CGDisableCursorLocationMagnification` | shaking the pointer doesn't make it larger | `false` | after signing out |
| `AppleIconAppearanceTheme` | icon and widget style, such as RegularDark or TintedAutomatic | not set | after signing out |
| `AppleIconAppearanceTintColor` | color of tinted icons | not set | after signing out |
| `AppleIconAppearanceCustomTintColor` | own color of tinted icons, as four numbers | not set | after signing out |
| `com.apple.sound.beep.sound` | alert sound, the file that it is in | not set | after signing out |
| `com.apple.sound.beep.feedback` | play feedback when the volume changes: 1 is on | `0` | after signing out |
| `com.apple.sound.beep.flash` | flash the screen when an alert sounds: 1 is on | `0` | after signing out |
| `com.apple.sound.uiaudio.enabled` | sound effects of the user interface: 0 is off | `1` | after signing out |
| `NSSmartReplyEnabled` | show suggested replies | `true` | when an app is opened again |
| `AppleLiveTextEnabled` | Live Text: select text in images | not set | when an app is opened again |
| `AppleMeasurementUnits` | measurement: Centimeters or Inches | not set | when an app is opened again |
| `AppleMetricUnits` | metric units | not set | when an app is opened again |
| `AppleTemperatureUnit` | temperature: Celsius or Fahrenheit | not set | when an app is opened again |
| `AppleCollationOrder` | sort order of lists | not set | when an app is opened again |
| `AppleLocale` | region | not set | after signing out |
| `TISRomanSwitchState` | Caps Lock switches to and from the last Latin input source: 0 off, 1 on | not set | after signing out |
| `AppleLanguages` | preferred languages, the first one first | not set | after signing out |
| `AppleFirstWeekday/gregorian` | first day of the week: 1 Sunday, 2 Monday | not set | when an app is opened again |
| `AppleICUDateFormatStrings/1` | short date format, such as y-MM-dd | not set | when an app is opened again |
| `AppleICUDateFormatStrings/2` | medium date format | not set | when an app is opened again |
| `AppleICUDateFormatStrings/3` | long date format | not set | when an app is opened again |
| `AppleICUDateFormatStrings/4` | full date format | not set | when an app is opened again |
| `AppleICUNumberSymbols/0` | number format: decimal separator | not set | when an app is opened again |
| `AppleICUNumberSymbols/1` | number format: grouping separator | not set | when an app is opened again |
| `AppleICUNumberSymbols/10` | number format: decimal separator of an amount of money | not set | when an app is opened again |
| `AppleICUNumberSymbols/17` | number format: grouping separator of an amount of money | not set | when an app is opened again |
| `NSUserQuotesArray` | smart quotes: how double and single ones start and end | not set | when an app is opened again |

### `com.apple.HIToolbox`

| Setting | What it is | Default | Takes effect |
|---|---|---|---|
| `AppleEnabledInputSources` | input sources, by their names | not set | after signing out |
| `AppleGlobalTextInputProperties/TextInputGlobalPropertyPerContextInput` | switch to a document's input source automatically | `false` | after signing out |

### `com.apple.symbolichotkeys`

| Setting | What it is | Default | Takes effect |
|---|---|---|---|
| `AppleSymbolicHotKeys` | macOS's keyboard shortcuts, by Apple's number for each | Apple's own | after signing out |

### `com.apple.dock`

The Dock, Mission Control and hot corners. The default size is 52 if the main display is 800 points high or less. On
some versions, macOS sets the bottom right corner to Quick Note on a new Mac, so neither that nor a corner without an
action is saved there.

| Setting | What it is | Default | Takes effect |
|---|---|---|---|
| `persistent-apps` | the apps in the Dock, in their order | Apple's own | Dock restarts |
| `autohide` | hide the Dock automatically | `false` | Dock restarts |
| `autohide-delay` | seconds before the hidden Dock shows | not set | Dock restarts |
| `autohide-time-modifier` | how long the hidden Dock takes to slide in | not set | Dock restarts |
| `tilesize` | Dock size | `64` or `52` | Dock restarts |
| `magnification` | magnify the Dock's icons | `false` | Dock restarts |
| `largesize` | size of a magnified icon | `128` | Dock restarts |
| `orientation` | the Dock's position: bottom, left or right | `bottom` | Dock restarts |
| `mineffect` | minimize windows using: genie, scale or suck | `genie` | Dock restarts |
| `minimize-to-application` | minimize windows into the app's icon | `false` | Dock restarts |
| `show-recents` | show suggested and recent apps in the Dock | `true` | Dock restarts |
| `show-process-indicators` | show dots under open apps | `true` | Dock restarts |
| `launchanim` | bounce apps as they open | `true` | Dock restarts |
| `static-only` | show only open apps in the Dock | `false` | Dock restarts |
| `scroll-to-open` | scroll on an icon to show its windows | `false` | Dock restarts |
| `mru-spaces` | rearrange Spaces by most recent use | `true` | Dock restarts |
| `expose-group-apps` | Mission Control groups windows by app | `false` | Dock restarts |
| `showMissionControlGestureEnabled` | the trackpad gesture for Mission Control | `true` | Dock restarts |
| `showAppExposeGestureEnabled` | the trackpad gesture for App Exposé | `false` | Dock restarts |
| `showDesktopGestureEnabled` | the trackpad gesture for Show Desktop | `true` | Dock restarts |
| `wvous-tl-corner` | hot corner, top left: 1 is none | `1` | Dock restarts |
| `wvous-tr-corner` | hot corner, top right: 1 is none | `1` | Dock restarts |
| `wvous-bl-corner` | hot corner, bottom left: 1 is none | `1` | Dock restarts |
| `wvous-br-corner` | hot corner, bottom right: 1 is none, 14 Quick Note | `1` or `14` | Dock restarts |
| `enterMissionControlByTopWindowDrag` | drag a window to the top of the screen for Mission Control | `true` | Dock restarts |
| `workspaces-auto-swoosh` | switch to a Space with the app's windows | `true` | Dock restarts |
| `wvous-tl-modifier` | keys held for the hot corner, top left: 0 is none | `0` | Dock restarts |
| `wvous-tr-modifier` | keys held for the hot corner, top right: 0 is none | `0` | Dock restarts |
| `wvous-bl-modifier` | keys held for the hot corner, bottom left: 0 is none | `0` | Dock restarts |
| `wvous-br-modifier` | keys held for the hot corner, bottom right: 0 is none | `0` | Dock restarts |
| `persistent-others` | the folders and files on the Dock's right side | Apple's own | Dock restarts |

### `com.apple.spaces`

| Setting | What it is | Default | Takes effect |
|---|---|---|---|
| `spans-displays` | one Space spans all displays | `false` | after signing out |

### `com.apple.WindowManager`

The desktop, Stage Manager and tiled windows.

| Setting | What it is | Default | Takes effect |
|---|---|---|---|
| `GloballyEnabled` | Stage Manager | `false` | WindowManager restarts |
| `EnableStandardClickToShowDesktop` | click the wallpaper to show the desktop, also outside Stage Manager | `true` | WindowManager restarts |
| `StandardHideDesktopIcons` | hide items on the desktop | `false` | WindowManager restarts |
| `StandardHideWidgets` | hide widgets on the desktop | `false` | WindowManager restarts |
| `EnableTilingByEdgeDrag` | drag a window to a screen edge to tile it | `true` | WindowManager restarts |
| `EnableTopTilingByEdgeDrag` | drag a window to the menu bar to fill the screen | `true` | WindowManager restarts |
| `EnableTilingOptionAccelerator` | hold Option while dragging a window to tile it | `true` | WindowManager restarts |
| `EnableTiledWindowMargins` | tiled windows have margins | `true` | WindowManager restarts |
| `HideDesktop` | hide items on the desktop in Stage Manager | `true` | WindowManager restarts |
| `AutoHide` | hide recent apps in Stage Manager | `false` | WindowManager restarts |
| `StageManagerHideWidgets` | hide widgets in Stage Manager | `false` | WindowManager restarts |
| `AppWindowGroupingBehavior` | Stage Manager shows an app's windows: 0 one at a time, 1 all at once | `1` | WindowManager restarts |

### `com.apple.widgets`

| Setting | What it is | Default | Takes effect |
|---|---|---|---|
| `widgetAppearance` | widgets on the desktop are: 0 monochrome, 1 in full color, 2 automatic | not set | after signing out |

### `com.apple.finder`

`DesktopViewSettings` is how the desktop looks (View > Show View Options), and `StandardViewSettings` how folders do, as
set with Use as Defaults there. A folder that has a view of its own keeps it: Finder stores that in the folder. If the
desktop has groups, an order by name isn't saved, since Finder sets that by itself then.

| Setting | What it is | Default | Takes effect |
|---|---|---|---|
| `AppleShowAllFiles` | show hidden files | `false` | Finder restarts |
| `ShowPathbar` | show the path bar | `false` | Finder restarts |
| `ShowStatusBar` | show the status bar | `false` | Finder restarts |
| `ShowSidebar` | show the sidebar | `true` | Finder restarts |
| `FXPreferredViewStyle` | default view: icnv icons, Nlsv list, clmv columns, glyv gallery | `icnv` | Finder restarts |
| `FXDefaultSearchScope` | search in: SCev this Mac, SCcf the current folder, SCsp the last place | `SCev` | Finder restarts |
| `NewWindowTarget` | new windows show: PfAF Recents, PfHm home, PfDe Desktop, PfDo Documents, PfLo another folder | `PfAF` | Finder restarts |
| `NewWindowTargetPath` | the folder that new windows show | not set | Finder restarts |
| `FinderSpawnTab` | open folders in tabs instead of new windows | `true` | Finder restarts |
| `_FXSortFoldersFirst` | keep folders on top in windows | `false` | Finder restarts |
| `_FXSortFoldersFirstOnDesktop` | keep folders on top on the desktop | `false` | Finder restarts |
| `_FXShowPosixPathInTitle` | show the full path in the title bar | `false` | Finder restarts |
| `FXEnableExtensionChangeWarning` | warn before changing an extension | `true` | Finder restarts |
| `FXRemoveOldTrashItems` | remove items from the Trash after 30 days | `false` | Finder restarts |
| `WarnOnEmptyTrash` | warn before emptying the Trash | `true` | Finder restarts |
| `ShowRecentTags` | show recent tags in the sidebar | `true` | Finder restarts |
| `ShowHardDrivesOnDesktop` | show hard disks on the desktop | `false` | Finder restarts |
| `ShowExternalHardDrivesOnDesktop` | show external disks on the desktop | `true` | Finder restarts |
| `ShowRemovableMediaOnDesktop` | show CDs, DVDs and iPods on the desktop | `true` | Finder restarts |
| `ShowMountedServersOnDesktop` | show connected servers on the desktop | `false` | Finder restarts |
| `CreateDesktop` | show icons on the desktop | `true` | Finder restarts |
| `QuitMenuItem` | Finder has a Quit item in its menu | `false` | Finder restarts |
| `FXPreferredGroupBy` | group items in windows by: None, Name, Kind, Size or another column | `None` | Finder restarts |
| `DesktopViewSettings/GroupBy` | stacks on the desktop, by: None, Kind, Tags or a date, such as Date Added | `None` | Finder restarts |
| `DesktopViewSettings/IconViewSettings/arrangeBy` | sort the desktop by: none, grid, name, kind, size, label or a date, such as dateAdded | `none` | Finder restarts |
| `DesktopViewSettings/IconViewSettings/iconSize` | icon size on the desktop | `64` | Finder restarts |
| `DesktopViewSettings/IconViewSettings/gridSpacing` | grid spacing on the desktop | `54` | Finder restarts |
| `DesktopViewSettings/IconViewSettings/textSize` | text size on the desktop | `12` | Finder restarts |
| `DesktopViewSettings/IconViewSettings/labelOnBottom` | names are below the icons on the desktop, not beside them | `true` | Finder restarts |
| `DesktopViewSettings/IconViewSettings/showItemInfo` | show item info on the desktop | `false` | Finder restarts |
| `DesktopViewSettings/IconViewSettings/showIconPreview` | icons on the desktop show a preview | `true` | Finder restarts |
| `StandardViewSettings/IconViewSettings/arrangeBy` | sort icon view by: none, grid, name, kind, size, label or a date, such as dateAdded | `none` | Finder restarts |
| `StandardViewSettings/IconViewSettings/iconSize` | icon size in icon view | `64` | Finder restarts |
| `StandardViewSettings/IconViewSettings/gridSpacing` | grid spacing in icon view | `54` | Finder restarts |
| `StandardViewSettings/IconViewSettings/textSize` | text size in icon view | `12` | Finder restarts |
| `StandardViewSettings/IconViewSettings/labelOnBottom` | names are below the icons in icon view, not beside them | `true` | Finder restarts |
| `StandardViewSettings/IconViewSettings/showItemInfo` | show item info in icon view | `false` | Finder restarts |
| `StandardViewSettings/IconViewSettings/showIconPreview` | icons in icon view show a preview | `true` | Finder restarts |
| `StandardViewSettings/ExtendedListViewSettingsV2/sortColumn` | sort list view by: name, dateModified, size, kind or another column | `name` | Finder restarts |
| `StandardViewSettings/ExtendedListViewSettingsV2/iconSize` | icon size in list view: 16 or 32 | `16` | Finder restarts |
| `StandardViewSettings/ExtendedListViewSettingsV2/textSize` | text size in list view | `13` | Finder restarts |
| `StandardViewSettings/ExtendedListViewSettingsV2/useRelativeDates` | list view has dates such as Yesterday | `true` | Finder restarts |
| `StandardViewSettings/ExtendedListViewSettingsV2/calculateAllSizes` | list view has the sizes of folders | `false` | Finder restarts |
| `StandardViewSettings/ExtendedListViewSettingsV2/showIconPreview` | icons in list view show a preview | `true` | Finder restarts |
| `StandardViewSettings/GalleryViewSettings/arrangeBy` | sort gallery view by: name, kind, size, label or a date, such as dateAdded | `name` | Finder restarts |
| `StandardViewSettings/GalleryViewSettings/iconSize` | thumbnail size in gallery view | `48` | Finder restarts |
| `StandardViewSettings/GalleryViewSettings/showIconPreview` | thumbnails in gallery view show a preview | `true` | Finder restarts |
| `ShowPreviewPane` | show the preview | `false` | Finder restarts |
| `FXArrangeGroupViewBy` | sort inside groups by | `Name` | Finder restarts |
| `RecentsArrangeGroupViewBy` | group Recents by | `Date Last Opened` | Finder restarts |
| `FontSizeCategory` | text size in Finder | `DEFAULT` | Finder restarts |
| `_FXEnableColumnAutoSizing` | columns are as wide as their names | `false` | Finder restarts |
| `FinderSounds` | Finder plays sounds | `true` | Finder restarts |
| `WarnOpeningItemsLimit` | warn before opening more items than this | `25` | Finder restarts |

### `com.apple.desktopservices`

| Setting | What it is | Default | Takes effect |
|---|---|---|---|
| `DSDontWriteNetworkStores` | no .DS_Store files on network drives | `false` | after signing out |
| `DSDontWriteUSBStores` | no .DS_Store files on USB drives | `false` | after signing out |

### `com.apple.screencapture`

Screenshots.

| Setting | What it is | Default | Takes effect |
|---|---|---|---|
| `location` | the folder for screenshots. Without it, they go to the desktop | not set | SystemUIServer restarts |
| `name` | how the name of a screenshot starts | not set | SystemUIServer restarts |
| `type` | screenshot format: png, jpg, heic, tiff or pdf | `png` | SystemUIServer restarts |
| `disable-shadow` | no shadow around the screenshot of a window | `false` | SystemUIServer restarts |
| `show-thumbnail` | show a thumbnail after a screenshot | `true` | SystemUIServer restarts |
| `include-date` | put the date in the name of a screenshot | `true` | SystemUIServer restarts |
| `save-selections` | remember the last selection | `true` | SystemUIServer restarts |
| `showsCursor` | show the pointer in screenshots | `false` | SystemUIServer restarts |
| `showsClicks` | show clicks in screen recordings | `false` | SystemUIServer restarts |
| `captureHDR` | capture in HDR | `false` | SystemUIServer restarts |
| `captureDelay` | seconds until a screenshot is taken | `0` | SystemUIServer restarts |
| `target` | screenshots and screen recordings go to: file, clipboard, preview, mail or messages | `file` | SystemUIServer restarts |
| `target-screenshot` | the same for screenshots alone | `file` | SystemUIServer restarts |
| `target-screenrecording` | the same for screen recordings alone | `file` | SystemUIServer restarts |
| `location-screenshot` | the folder for screenshots alone | not set | SystemUIServer restarts |
| `location-screenrecording` | the folder for screen recordings alone | not set | SystemUIServer restarts |

### `com.apple.menuextra.clock`

| Setting | What it is | Default | Takes effect |
|---|---|---|---|
| `ShowSeconds` | the clock shows seconds | `false` | ControlCenter restarts |
| `ShowDayOfWeek` | the clock shows the day of the week | `true` | ControlCenter restarts |
| `ShowDate` | the clock shows the date: 0 when there is room, 1 always, 2 never | `0` | ControlCenter restarts |
| `IsAnalog` | analog clock | `false` | ControlCenter restarts |
| `FlashDateSeparators` | flash the clock's separators | `false` | ControlCenter restarts |
| `ShowAMPM` | the clock shows AM and PM | `true` | ControlCenter restarts |

### `currentHost com.apple.controlcenter`

| Setting | What it is | Default | Takes effect |
|---|---|---|---|
| `BatteryShowPercentage` | battery percentage in the menu bar | `false` | ControlCenter restarts |
| `BatteryShowEnergyMode` | when the battery menu shows the energy mode: 0 or 1 | `1` | ControlCenter restarts |
| `AirplayReceiverEnabled` | AirPlay Receiver | `true` | ControlCenter restarts |

### `com.apple.controlcenter`

| Setting | What it is | Default | Takes effect |
|---|---|---|---|
| `ShowLiveActivitiesAtLockScreen` | show Live Activities when locked | `true` | after signing out |

### `com.apple.AppleMultitouchTrackpad`

The trackpad that is built in. macOS keeps a gesture in three places, and System Settings writes it to each of them:
here, in the next table for a wireless trackpad, and in the one after that, where it reads its switches. So a gesture
that you changed is three lines in `settings.toml`. To leave it out, add all three names to `skip`.

| Setting | What it is | Default | Takes effect |
|---|---|---|---|
| `Clicking` | tap to click: 1 is on | `0` | after signing out |
| `Dragging` | double-tap to drag: 1 is on | `0` | after signing out |
| `DragLock` | drag lock: 1 is on | `0` | after signing out |
| `TrackpadThreeFingerDrag` | three-finger drag | `false` | after signing out |
| `TrackpadRightClick` | secondary click with two fingers | `true` | after signing out |
| `TrackpadCornerSecondaryClick` | secondary click in a corner: 0 off, 1 left, 2 right | `0` | after signing out |
| `FirstClickThreshold` | click pressure: 0 light, 1 medium, 2 firm | `1` | after signing out |
| `ActuationStrength` | sound of a click: 0 is Quiet Click | `1` | after signing out |
| `ForceSuppressed` | Force Click is off | `false` | after signing out |
| `SecondClickThreshold` | pressure of a Force Click: 0 light, 1 medium, 2 firm | `1` | after signing out |
| `ActuateDetents` | haptic feedback: 1 is on | `1` | after signing out |
| `TrackpadPinch` | zoom with two fingers: 0 off, 1 on | `1` | after signing out |
| `TrackpadRotate` | rotate with two fingers: 0 off, 1 on | `1` | after signing out |
| `TrackpadTwoFingerDoubleTapGesture` | smart zoom with two fingers: 0 off, 1 on | `1` | after signing out |
| `TrackpadTwoFingerFromRightEdgeSwipeGesture` | Notification Center with two fingers from the right edge: 0 off, 3 on | `3` | after signing out |
| `TrackpadThreeFingerHorizSwipeGesture` | swipe left or right with three fingers: 0 off, 1 pages, 2 full-screen apps | `2` | after signing out |
| `TrackpadFourFingerHorizSwipeGesture` | swipe left or right with four fingers: 0 off, 2 full-screen apps | `2` | after signing out |
| `TrackpadThreeFingerVertSwipeGesture` | swipe up or down with three fingers: 0 off, 2 Mission Control and App Exposé | `2` | after signing out |
| `TrackpadFourFingerVertSwipeGesture` | swipe up or down with four fingers: 0 off, 2 Mission Control and App Exposé | `2` | after signing out |
| `TrackpadFourFingerPinchGesture` | pinch or spread four fingers: 0 off, 2 apps and desktop | `2` | after signing out |
| `TrackpadFiveFingerPinchGesture` | pinch or spread five fingers: 0 off, 2 apps and desktop | `2` | after signing out |
| `TrackpadMomentumScroll` | scrolling with inertia | `true` | after signing out |
| `TrackpadScroll` | use the trackpad for scrolling | `true` | after signing out |

### `com.apple.driver.AppleBluetoothMultitouch.trackpad`

A wireless trackpad.

| Setting | What it is | Default | Takes effect |
|---|---|---|---|
| `Clicking` | tap to click: 1 is on | `0` | after signing out |
| `Dragging` | double-tap to drag: 1 is on | `0` | after signing out |
| `DragLock` | drag lock: 1 is on | `0` | after signing out |
| `TrackpadThreeFingerDrag` | three-finger drag | `false` | after signing out |
| `TrackpadRightClick` | secondary click with two fingers | `true` | after signing out |
| `TrackpadCornerSecondaryClick` | secondary click in a corner: 0 off, 1 left, 2 right | `0` | after signing out |
| `TrackpadPinch` | zoom with two fingers: 0 off, 1 on | `1` | after signing out |
| `TrackpadRotate` | rotate with two fingers: 0 off, 1 on | `1` | after signing out |
| `TrackpadTwoFingerDoubleTapGesture` | smart zoom with two fingers: 0 off, 1 on | `1` | after signing out |
| `TrackpadTwoFingerFromRightEdgeSwipeGesture` | Notification Center with two fingers from the right edge: 0 off, 3 on | `3` | after signing out |
| `TrackpadThreeFingerHorizSwipeGesture` | swipe left or right with three fingers: 0 off, 1 pages, 2 full-screen apps | `2` | after signing out |
| `TrackpadFourFingerHorizSwipeGesture` | swipe left or right with four fingers: 0 off, 2 full-screen apps | `2` | after signing out |
| `TrackpadThreeFingerVertSwipeGesture` | swipe up or down with three fingers: 0 off, 2 Mission Control and App Exposé | `2` | after signing out |
| `TrackpadFourFingerVertSwipeGesture` | swipe up or down with four fingers: 0 off, 2 Mission Control and App Exposé | `2` | after signing out |
| `TrackpadFourFingerPinchGesture` | pinch or spread four fingers: 0 off, 2 apps and desktop | `2` | after signing out |
| `TrackpadFiveFingerPinchGesture` | pinch or spread five fingers: 0 off, 2 apps and desktop | `2` | after signing out |
| `TrackpadMomentumScroll` | scrolling with inertia | `true` | after signing out |
| `TrackpadScroll` | use the trackpad for scrolling | `true` | after signing out |

### `currentHost NSGlobalDomain`

The same gestures once more. System Settings shows what is here.

| Setting | What it is | Default | Takes effect |
|---|---|---|---|
| `com.apple.mouse.tapBehavior` | tap to click: 0 off, 1 on, 2 with dragging, 3 with drag lock | `0` | after signing out |
| `com.apple.trackpad.enableSecondaryClick` | secondary click with two fingers | `true` | after signing out |
| `com.apple.trackpad.trackpadCornerClickBehavior` | secondary click in a corner: 0 is off | `0` | after signing out |
| `com.apple.trackpad.threeFingerDragGesture` | three-finger drag | `false` | after signing out |
| `com.apple.trackpad.pinchGesture` | zoom with two fingers | `true` | after signing out |
| `com.apple.trackpad.rotateGesture` | rotate with two fingers | `true` | after signing out |
| `com.apple.trackpad.twoFingerDoubleTapGesture` | smart zoom with two fingers: 0 off, 1 on | `1` | after signing out |
| `com.apple.trackpad.twoFingerFromRightEdgeSwipeGesture` | Notification Center with two fingers from the right edge: 0 off, 3 on | `3` | after signing out |
| `com.apple.trackpad.threeFingerHorizSwipeGesture` | swipe left or right with three fingers: 0 off, 1 pages, 2 full-screen apps | `2` | after signing out |
| `com.apple.trackpad.fourFingerHorizSwipeGesture` | swipe left or right with four fingers: 0 off, 2 full-screen apps | `2` | after signing out |
| `com.apple.trackpad.threeFingerVertSwipeGesture` | swipe up or down with three fingers: 0 off, 2 Mission Control and App Exposé | `2` | after signing out |
| `com.apple.trackpad.fourFingerVertSwipeGesture` | swipe up or down with four fingers: 0 off, 2 Mission Control and App Exposé | `2` | after signing out |
| `com.apple.trackpad.fourFingerPinchSwipeGesture` | pinch or spread four fingers: 0 off, 2 apps and desktop | `2` | after signing out |
| `com.apple.trackpad.fiveFingerPinchSwipeGesture` | pinch or spread five fingers: 0 off, 2 apps and desktop | `2` | after signing out |
| `com.apple.trackpad.momentumScroll` | scrolling with inertia | `true` | after signing out |
| `com.apple.trackpad.scrollBehavior` | use the trackpad for scrolling: 0 off, 2 on | `2` | after signing out |
| `AppleFontSmoothing` | font smoothing: 0 off, 1 light, 2 medium, 3 strong | not set | after signing out |
| `com.apple.keyboard.modifiermapping.*` | modifier keys that do what another one does, by Apple's number for each | not set | after signing out |

### `com.apple.AppleMultitouchMouse`

A Magic Mouse with a cable. System Settings writes its gestures here and to the next table.

| Setting | What it is | Default | Takes effect |
|---|---|---|---|
| `MouseButtonMode` | secondary click of a Magic Mouse: OneButton off, TwoButton right side, TwoButtonSwapped left side | `OneButton` | after signing out |
| `MouseOneFingerDoubleTapGesture` | smart zoom, double-tap with one finger: 0 is off | `0` | after signing out |
| `MouseTwoFingerHorizSwipeGesture` | swipe with two fingers: 0 off, 1 pages, 2 full-screen apps | `2` | after signing out |
| `MouseTwoFingerDoubleTapGesture` | Mission Control, double-tap with two fingers: 0 off, 3 on | `3` | after signing out |
| `MouseMomentumScroll` | scrolling with inertia | `true` | after signing out |

### `com.apple.driver.AppleBluetoothMultitouch.mouse`

A wireless Magic Mouse.

| Setting | What it is | Default | Takes effect |
|---|---|---|---|
| `MouseButtonMode` | secondary click of a Magic Mouse: OneButton off, TwoButton right side, TwoButtonSwapped left side | `OneButton` | after signing out |
| `MouseOneFingerDoubleTapGesture` | smart zoom, double-tap with one finger: 0 is off | `0` | after signing out |
| `MouseTwoFingerHorizSwipeGesture` | swipe with two fingers: 0 off, 1 pages, 2 full-screen apps | `2` | after signing out |
| `MouseTwoFingerDoubleTapGesture` | Mission Control, double-tap with two fingers: 0 off, 3 on | `3` | after signing out |
| `MouseMomentumScroll` | scrolling with inertia | `true` | after signing out |

### `currentHost com.apple.screensaver`

| Setting | What it is | Default | Takes effect |
|---|---|---|---|
| `idleTime` | seconds until the screen saver starts: 0 is never | `1200` | after signing out |

### `com.apple.screensaver`

| Setting | What it is | Default | Takes effect |
|---|---|---|---|
| `tokenRemovalAction` | start the screen saver when a smart card is removed: 1 is on | `0` | after signing out |

### `com.apple.Terminal`

`Clear Dark` is the default of macOS 26 and 27. `Basic` is the older one, which a Mac can keep after an update.

| Setting | What it is | Default | Takes effect |
|---|---|---|---|
| `Default Window Settings` | Terminal's default profile | `Clear Dark` or `Basic` | when an app is opened again |
| `Startup Window Settings` | the profile of Terminal's first window | `Clear Dark` or `Basic` | when an app is opened again |
| `SecureKeyboardEntry` | secure keyboard entry in Terminal | `false` | when an app is opened again |
| `Window Settings` | Terminal's profiles | Apple's own | when an app is opened again |
| `NewWindowSettingsBehavior` | new Terminal windows open with: 1 the default profile, 2 the same profile | `1` | when an app is opened again |
| `NewTabSettingsBehavior` | new Terminal tabs open with: 1 the default profile, 2 the same profile | `2` | when an app is opened again |
| `FocusFollowsMouse` | focus follows the pointer in Terminal | `false` | when an app is opened again |
| `NewWindowWorkingDirectoryBehavior` | the folder that new Terminal windows open in | not set | when an app is opened again |
| `NewTabWorkingDirectoryBehavior` | the folder that new Terminal tabs open in | not set | when an app is opened again |
| `Command1Through9SwitchesTabs` | Command-1 to Command-9 switch tabs in Terminal | not set | when an app is opened again |

### `com.apple.sharingd`

AirDrop. Everyone stays until you change it. Only an iPhone goes back to Contacts Only after ten minutes.

| Setting | What it is | Default | Takes effect |
|---|---|---|---|
| `DiscoverableMode` | who can find this Mac with AirDrop: Off or Everyone | `Contacts Only` | after signing out |

### `currentHost com.apple.coreservices.useractivityd`

Handoff.

| Setting | What it is | Default | Takes effect |
|---|---|---|---|
| `ActivityAdvertisingAllowed` | Handoff to other devices | `true` | after signing out |
| `ActivityReceivingAllowed` | Handoff from other devices | `true` | after signing out |

### `currentHost com.apple.universalcontrol`

One keyboard and pointer for several devices.

| Setting | What it is | Default | Takes effect |
|---|---|---|---|
| `Disable` | no pointer and keyboard shared with nearby devices | `false` | after signing out |
| `DisableMagicEdges` | pushing the pointer through a screen edge doesn't connect a nearby device | `false` | after signing out |

### `currentHost com.apple.Bluetooth`

| Setting | What it is | Default | Takes effect |
|---|---|---|---|
| `PrefKeyServicesEnabled` | Bluetooth Sharing | `false` | after signing out |

### `com.apple.AdLib`

| Setting | What it is | Default | Takes effect |
|---|---|---|---|
| `allowApplePersonalizedAdvertising` | Apple's personalized ads | `false` | when an app is opened again |

### `com.apple.speech.synthesis.general.prefs`

Spoken Content, in the settings for accessibility.

| Setting | What it is | Default | Takes effect |
|---|---|---|---|
| `SpokenUIUseSpeakingHotKeyFlag` | speak the selection | `false` | after signing out |
| `TalkingAlertsSpeakTextFlag` | speak announcements | `false` | after signing out |

### `com.apple.universalaccess`

Accessibility. To restore these, the app that kitroll runs in needs [Full Disk Access](full-disk-access.md).

| Setting | What it is | Default | Takes effect |
|---|---|---|---|
| `reduceMotion` | reduce motion | `false` | after signing out |
| `reduceTransparency` | reduce transparency | `false` | after signing out |
| `increaseContrast` | increase contrast | `false` | after signing out |
| `differentiateWithoutColor` | differentiate without color | `false` | after signing out |
| `showWindowTitlebarIcons` | show window title icons | `false` | after signing out |
| `showToolbarButtonShapes` | show toolbar button shapes | `false` | after signing out |
| `mouseDriverCursorSize` | pointer size: 1 is normal, 4 the largest | `1` | after signing out |
| `closeViewHotkeysEnabled` | zoom with keyboard shortcuts | `false` | after signing out |
| `closeViewScrollWheelToggle` | zoom by scrolling with a modifier key | `false` | after signing out |
| `closeViewScrollWheelModifiersInt` | the modifier key for zooming by scrolling: 262144 is Control | `262144` | after signing out |
| `closeViewTrackpadGestureZoomEnabled` | zoom with a trackpad gesture | `false` | after signing out |
| `closeViewZoomMode` | zoom style: 0 is full screen | `0` | after signing out |
| `closeViewPanningMode` | when the zoomed image moves | `1` | after signing out |
| `closeViewZoomFollowsFocus` | zoom follows the keyboard focus | `false` | after signing out |
| `closeViewSmoothImages` | smooth zoomed images | `true` | after signing out |
| `hoverTextEnabled` | Hover Text | `false` | after signing out |
| `hoverTextFontSize` | Hover Text: text size | `60` | after signing out |
| `hoverTextModifier` | Hover Text: the key to hold | `2` | after signing out |
| `hoverTextActivationLockMode` | Hover Text: what pressing the key three times does | `0` | after signing out |
| `hoverTypingEnabled` | Hover Typing | `false` | after signing out |
| `hoverTypingFontSize` | Hover Typing: text size | `60` | after signing out |
| `hoverColorEnabled` | Hover Color | `false` | after signing out |
| `stickyKey` | Sticky Keys | `false` | after signing out |
| `useStickyKeysShortcutKeys` | pressing Shift five times turns Sticky Keys on or off | `false` | after signing out |
| `stickyKeyBeepOnModifier` | Sticky Keys: beep when a modifier key is set | `true` | after signing out |
| `stickyKeyShowWindow` | Sticky Keys: show the pressed keys | `true` | after signing out |
| `stickyKeysLocation` | Sticky Keys: the corner for the pressed keys | `0` | after signing out |
| `slowKey` | Slow Keys | `false` | after signing out |
| `slowKeyBeepOn` | Slow Keys: click sounds | `false` | after signing out |
| `slowKeyDelay` | Slow Keys: delay in milliseconds | `250` | after signing out |
| `keyboardAccessEnabled` | Full Keyboard Access | `false` | after signing out |
| `virtualKeyboardOnOff` | Accessibility Keyboard | `false` | after signing out |
| `typingEchoEnabled` | speak typing feedback | `false` | after signing out |
| `typingEchoOptions` | what typing feedback speaks | `5` | after signing out |
| `useMouseKeysShortcutKeys` | pressing Option five times turns Mouse Keys on or off | `false` | after signing out |
| `mouseDriverInitialDelay` | Mouse Keys: initial delay | `1` | after signing out |
| `mouseDriverMaxSpeed` | Mouse Keys: maximum speed | `11` | after signing out |
| `mouseDriverIgnoreTrackpad` | ignore the built-in trackpad when a mouse is connected | `false` | after signing out |
| `alternateMouseButtonsEnabled` | alternate pointer actions | `false` | after signing out |
| `liveSpeechEnabled` | Live Speech | `false` | after signing out |
| `cursorOutline/red` | pointer outline color: red, from 0 to 1 | not set | after signing out |
| `cursorOutline/green` | pointer outline color: green, from 0 to 1 | not set | after signing out |
| `cursorOutline/blue` | pointer outline color: blue, from 0 to 1 | not set | after signing out |
| `cursorOutline/alpha` | pointer outline color: alpha, from 0 to 1 | not set | after signing out |
| `cursorFill/red` | pointer fill color: red, from 0 to 1 | not set | after signing out |
| `cursorFill/green` | pointer fill color: green, from 0 to 1 | not set | after signing out |
| `cursorFill/blue` | pointer fill color: blue, from 0 to 1 | not set | after signing out |
| `cursorFill/alpha` | pointer fill color: alpha, from 0 to 1 | not set | after signing out |

### `com.apple.Spotlight`

| Setting | What it is | Default | Takes effect |
|---|---|---|---|
| `EnabledPreferenceRules` | results from apps and the system that Spotlight hides | `[]` | after signing out |
| `DisabledUTTypes` | kinds of files that Spotlight hides | `[]` | after signing out |

### `com.apple.TextEdit`

| Setting | What it is | Default | Takes effect |
|---|---|---|---|
| `RichText` | new documents are rich text | `true` | when an app is opened again |
