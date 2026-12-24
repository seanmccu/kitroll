# macOS settings

Which of macOS's own settings kitroll saves, and when they take effect after an apply. A change to the list changes this
page in the same pull request.

## What is saved

Only what somebody chose, as far as kitroll can tell. You don't pick the settings: kitroll has a list of them, and saves
each one on it that was changed on this Mac. macOS doesn't note who set a value, so kitroll goes by the default:

- **It has a default,** and this Mac has another value. If macOS has more than one, such as an older and a newer, none of
  them is saved.
- **It is "not set"** in the tables below: macOS has no value until somebody chooses one, so any value is saved.

If you choose the value that is a default, kitroll can't tell that from a Mac that nobody changed, and doesn't save it.
What macOS may set by itself in a way that looks like your choice is [not on the list](#left-off-the-list).

They are in `settings.toml`, in this Mac's folder in the [settings repo](settings-repo.md#the-files-kitroll-writes).

- **The name of a setting** is `setting`, its domain and its own name, such as `setting com.apple.dock tilesize`. A
  domain is what macOS calls the settings that belong together, and `NSGlobalDomain` has those that all apps share.
- **To leave one out,** add its name to `skip` in [`kitroll.toml`](settings-repo.md#kitrolltoml).
  `setting com.apple.dock` leaves out all of a domain.
- **`currentHost` in front of a domain** means that macOS keeps the setting apart for this one Mac, as with
  `defaults -currentHost`. kitroll saves and applies it like the others.
- **A folder in your home folder** is saved with `~` in place of its path, so it works on a Mac where your account has
  another name. kitroll doesn't make the folder.
- **Dark is saved only if you chose it.** On Auto, macOS turns it on and off by itself, so only Auto is saved. With
  Dark, `settings.toml` also says that Auto is off.
- **macOS protects some domains,** such as TextEdit's. To read those, the app that kitroll runs in needs Full Disk
  Access. Without it, `kitroll status` names the domain, and what is saved of it already stays and waits.

## When a setting takes effect

An apply sets everything first, and then restarts the processes that need it, once each. macOS starts them again by
itself.

- **Only these are restarted,** and only for a setting that changed: Dock, Finder, ControlCenter, SystemUIServer and
  WindowManager. A restart of Finder stops a copy that it is making, so wait with the apply until that is done.
- **No other app is restarted,** since it could have unsaved work, and kitroll itself often runs in Terminal. An app has
  the setting once you open it again.
- **Some need you to sign out and in again.** An apply names them at its end.

## Left off the list

macOS may set these by itself, and nothing shows whether somebody chose the value. Set them by hand on a new Mac.

- **What the Globe key does** (`com.apple.HIToolbox`, `AppleFnUsageType`). macOS writes it when the shortcut for
  Dictation changes. As long as it isn't set, macOS goes by the keyboard and its input sources, so there is no default
  to compare with.

## The list

Not on it yet: keyboard shortcuts, the apps in the Dock, how Finder shows folders and Terminal's profiles, which come
with [#6](https://github.com/seanmccu/kitroll/issues/6), and Safari's settings, with
[#16](https://github.com/seanmccu/kitroll/issues/16). Settings that need an administrator, such as power and sharing,
are [left to you](settings-repo.md#settings-that-need-an-administrator).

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
| `com.apple.sound.beep.volume` | alert volume: 1 is the loudest | `1` | after signing out |

### `com.apple.dock`

The Dock, Mission Control and hot corners. The default size is 52 if the main display is 800 points high or less. On some
versions, macOS sets the bottom right corner to Quick Note on a new Mac, so neither that nor a corner without an action
is saved there.

| Setting | What it is | Default | Takes effect |
|---|---|---|---|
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
| `wvous-tl-corner` | hot corner, top left: 1 is none | `1` | Dock restarts |
| `wvous-tr-corner` | hot corner, top right: 1 is none | `1` | Dock restarts |
| `wvous-bl-corner` | hot corner, bottom left: 1 is none | `1` | Dock restarts |
| `wvous-br-corner` | hot corner, bottom right: 1 is none, 14 Quick Note | `1` or `14` | Dock restarts |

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

### `com.apple.finder`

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

### `com.apple.menuextra.clock`

| Setting | What it is | Default | Takes effect |
|---|---|---|---|
| `ShowSeconds` | the clock shows seconds | `false` | ControlCenter restarts |
| `ShowDayOfWeek` | the clock shows the day of the week | `true` | ControlCenter restarts |
| `ShowDate` | the clock shows the date: 0 when there is room, 1 always, 2 never | `0` | ControlCenter restarts |
| `IsAnalog` | analog clock | `false` | ControlCenter restarts |
| `FlashDateSeparators` | flash the clock's separators | `false` | ControlCenter restarts |

### `currentHost com.apple.controlcenter`

| Setting | What it is | Default | Takes effect |
|---|---|---|---|
| `BatteryShowPercentage` | battery percentage in the menu bar | `false` | ControlCenter restarts |

### `com.apple.AppleMultitouchTrackpad`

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

### `currentHost com.apple.screensaver`

| Setting | What it is | Default | Takes effect |
|---|---|---|---|
| `idleTime` | seconds until the screen saver starts: 0 is never | `1200` | after signing out |

### `com.apple.Terminal`

`Clear Dark` is the default of macOS 26 and 27. `Basic` is the older one, which a Mac can keep after an update.

| Setting | What it is | Default | Takes effect |
|---|---|---|---|
| `Default Window Settings` | Terminal's default profile | `Clear Dark` or `Basic` | when an app is opened again |
| `Startup Window Settings` | the profile of Terminal's first window | `Clear Dark` or `Basic` | when an app is opened again |
| `SecureKeyboardEntry` | secure keyboard entry in Terminal | `false` | when an app is opened again |

### `com.apple.TextEdit`

| Setting | What it is | Default | Takes effect |
|---|---|---|---|
| `RichText` | new documents are rich text | `true` | when an app is opened again |
