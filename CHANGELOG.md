# Changelog

## Unreleased

- Features
  - `kitroll add` adds a Mac to a private git repo of your own, with what is on it now ([#26](https://github.com/seanmccu/kitroll/pull/26), [#27](https://github.com/seanmccu/kitroll/pull/27), [#59](https://github.com/seanmccu/kitroll/pull/59), [#102](https://github.com/seanmccu/kitroll/pull/102))
  - `kitroll add` opens the list of what it saves in your editor, to delete what it shouldn't ([#59](https://github.com/seanmccu/kitroll/pull/59))
  - `kitroll save` saves the config files you list, after a scan for secrets ([#24](https://github.com/seanmccu/kitroll/pull/24), [#26](https://github.com/seanmccu/kitroll/pull/26), [#27](https://github.com/seanmccu/kitroll/pull/27))
  - `kitroll restore` brings them back, and keeps what it replaces in `~/.kitroll/backup` ([#28](https://github.com/seanmccu/kitroll/pull/28), [#102](https://github.com/seanmccu/kitroll/pull/102))
  - Apps and command-line tools are saved in a `Brewfile`, and `kitroll restore` installs what is missing with Homebrew ([#33](https://github.com/seanmccu/kitroll/pull/33))
  - `kitroll restore` asks whether somebody is signed in to the App Store before it installs apps from there, and without a yes they wait and the rest goes on ([#98](https://github.com/seanmccu/kitroll/pull/98))
  - Apps you installed by hand are saved as their Homebrew cask, or as a download that is left to you ([#32](https://github.com/seanmccu/kitroll/pull/32), [#34](https://github.com/seanmccu/kitroll/pull/34))
  - macOS settings that you changed, such as the Dock with its apps and folders, Finder, the trackpad and mouse, sounds, the languages and region, accessibility, input sources, keyboard shortcuts and Terminal's profiles, are saved without picking them, and `kitroll restore` sets them on another Mac ([#38](https://github.com/seanmccu/kitroll/pull/38), [#40](https://github.com/seanmccu/kitroll/pull/40), [#41](https://github.com/seanmccu/kitroll/pull/41), [#42](https://github.com/seanmccu/kitroll/pull/42), [#43](https://github.com/seanmccu/kitroll/pull/43), [#44](https://github.com/seanmccu/kitroll/pull/44))
  - Settings of apps that aren't Apple's are saved without picking them, but for what looks private or like the app's own state ([#51](https://github.com/seanmccu/kitroll/pull/51), [#52](https://github.com/seanmccu/kitroll/pull/52), [#54](https://github.com/seanmccu/kitroll/pull/54))
  - An app that keeps its settings to itself can export and import them, with two commands in `kitroll.toml` that kitroll runs once you approve them, and it checks that an import worked ([#55](https://github.com/seanmccu/kitroll/pull/55), [#60](https://github.com/seanmccu/kitroll/pull/60))
  - `kitroll restore` never quits an app: it names the ones to close before it asks, and the settings of one that is running wait ([#56](https://github.com/seanmccu/kitroll/pull/56))
  - `kitroll status` names the apps that it found no settings of, with where to look for them ([#57](https://github.com/seanmccu/kitroll/pull/57))
  - Without Full Disk Access, kitroll says once in each run what it skips, which app needs the access and how to turn it on ([#63](https://github.com/seanmccu/kitroll/pull/63))
  - Settings that need an administrator, such as Remote Login and power, are saved if you changed them, and `kitroll checklist` says what to do where a Mac differs ([#36](https://github.com/seanmccu/kitroll/pull/36), [#39](https://github.com/seanmccu/kitroll/pull/39))
  - What you allowed an app, such as Accessibility or a system extension, is saved, and `kitroll checklist` opens the right pane for each on another Mac ([#70](https://github.com/seanmccu/kitroll/pull/70))
  - `kitroll checklist` goes through what only you can do on a Mac, such as apps to download or to close, settings that need an administrator and your own `steps`, and opens the right place for each ([#68](https://github.com/seanmccu/kitroll/pull/68), [#69](https://github.com/seanmccu/kitroll/pull/69))
  - `kitroll restore` with the URL of your settings repo makes a Mac one that the repo has, after it was wiped or on a new one in its place, and ends with the checklist ([#46](https://github.com/seanmccu/kitroll/pull/46), [#47](https://github.com/seanmccu/kitroll/pull/47), [#59](https://github.com/seanmccu/kitroll/pull/59), [#69](https://github.com/seanmccu/kitroll/pull/69), [#102](https://github.com/seanmccu/kitroll/pull/102))
  - `setup.sh` sets up a new Mac with one command: it installs Homebrew, git and kitroll, signs in to GitHub and restores the Mac from your settings repo ([#67](https://github.com/seanmccu/kitroll/pull/67), [#101](https://github.com/seanmccu/kitroll/pull/101))
  - `kitroll compare` shows what differs from another Mac in the repo, and takes over what you choose ([#48](https://github.com/seanmccu/kitroll/pull/48))
  - `kitroll status` shows what differs, what waits for a restore and what isn't saved ([#28](https://github.com/seanmccu/kitroll/pull/28))
  - `kitroll config` shows the settings and where each came from ([#20](https://github.com/seanmccu/kitroll/pull/20))
  - Every command leaves a log without values in `~/.kitroll/logs`, and `--verbose` shows it as it happens ([#20](https://github.com/seanmccu/kitroll/pull/20))
