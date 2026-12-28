# Changelog

## 0.1.0 - 2026-12-27

- Features
  - `kitroll add` adds a Mac to a private git repo of your own, with what is on it now ([#26](https://github.com/seanmccu/kitroll/pull/26), [#27](https://github.com/seanmccu/kitroll/pull/27), [#59](https://github.com/seanmccu/kitroll/pull/59), [#102](https://github.com/seanmccu/kitroll/pull/102))
  - `kitroll add` opens the list of what it saves in your editor, to delete what it shouldn't ([#59](https://github.com/seanmccu/kitroll/pull/59))
  - `kitroll save` saves the config files you list, after a scan for secrets ([#24](https://github.com/seanmccu/kitroll/pull/24), [#26](https://github.com/seanmccu/kitroll/pull/26), [#27](https://github.com/seanmccu/kitroll/pull/27))
  - `kitroll apply` brings them back, and keeps what it replaces in `~/.kitroll/backup` ([#28](https://github.com/seanmccu/kitroll/pull/28))
  - Apps and command-line tools are saved, and `kitroll apply` installs what is missing ([#33](https://github.com/seanmccu/kitroll/pull/33))
  - `kitroll apply` asks if you are signed in to the App Store before it installs its apps ([#98](https://github.com/seanmccu/kitroll/pull/98))
  - Apps you installed by hand are saved as their Homebrew cask, or as a download for you ([#32](https://github.com/seanmccu/kitroll/pull/32), [#34](https://github.com/seanmccu/kitroll/pull/34))
  - macOS settings that you changed are saved without picking them, and set on another Mac ([#38](https://github.com/seanmccu/kitroll/pull/38), [#40](https://github.com/seanmccu/kitroll/pull/40), [#41](https://github.com/seanmccu/kitroll/pull/41), [#42](https://github.com/seanmccu/kitroll/pull/42), [#43](https://github.com/seanmccu/kitroll/pull/43), [#44](https://github.com/seanmccu/kitroll/pull/44))
  - Settings of other apps are saved without picking them, but for what looks private ([#51](https://github.com/seanmccu/kitroll/pull/51), [#52](https://github.com/seanmccu/kitroll/pull/52), [#54](https://github.com/seanmccu/kitroll/pull/54))
  - An app can export and import its settings, with commands that you approve ([#55](https://github.com/seanmccu/kitroll/pull/55), [#60](https://github.com/seanmccu/kitroll/pull/60))
  - `kitroll apply` never quits an app: it names the ones to close, and their settings wait ([#56](https://github.com/seanmccu/kitroll/pull/56))
  - `kitroll status` names the apps that it found no settings of, with where to look ([#57](https://github.com/seanmccu/kitroll/pull/57))
  - kitroll says what it skips without Full Disk Access, and how to turn that on ([#63](https://github.com/seanmccu/kitroll/pull/63))
  - Settings that need an administrator are saved, and `kitroll checklist` says what to do ([#36](https://github.com/seanmccu/kitroll/pull/36), [#39](https://github.com/seanmccu/kitroll/pull/39))
  - What you allowed an app is saved, and `kitroll checklist` opens the right pane for it ([#70](https://github.com/seanmccu/kitroll/pull/70))
  - `kitroll checklist` goes through what only you can do, and opens the right place for it ([#68](https://github.com/seanmccu/kitroll/pull/68), [#69](https://github.com/seanmccu/kitroll/pull/69))
  - `kitroll restore` restores a Mac from the repo, and ends with the checklist ([#46](https://github.com/seanmccu/kitroll/pull/46), [#47](https://github.com/seanmccu/kitroll/pull/47), [#59](https://github.com/seanmccu/kitroll/pull/59), [#69](https://github.com/seanmccu/kitroll/pull/69), [#102](https://github.com/seanmccu/kitroll/pull/102))
  - `setup.sh` installs kitroll and restores a new Mac with one command ([#67](https://github.com/seanmccu/kitroll/pull/67), [#101](https://github.com/seanmccu/kitroll/pull/101), [#105](https://github.com/seanmccu/kitroll/pull/105))
  - `kitroll compare` shows what differs from another Mac, and takes over what you choose ([#48](https://github.com/seanmccu/kitroll/pull/48))
  - `kitroll status` shows what differs, what waits for an apply and what isn't saved ([#28](https://github.com/seanmccu/kitroll/pull/28))
  - `kitroll config` shows the settings and where each came from ([#20](https://github.com/seanmccu/kitroll/pull/20))
  - Every command leaves a log without values in `~/.kitroll/logs`, and `--verbose` shows it ([#20](https://github.com/seanmccu/kitroll/pull/20))
