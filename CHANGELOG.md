# Changelog

## Unreleased

- Features
  - `kitroll init` sets up the first Mac with a private git repo of your own ([#26](https://github.com/seanmccu/kitroll/pull/26), [#27](https://github.com/seanmccu/kitroll/pull/27))
  - `kitroll save` saves the config files you list, after a scan for secrets ([#24](https://github.com/seanmccu/kitroll/pull/24), [#26](https://github.com/seanmccu/kitroll/pull/26), [#27](https://github.com/seanmccu/kitroll/pull/27))
  - `kitroll apply` brings them back, and keeps what it replaces in `~/.kitroll/backup` ([#28](https://github.com/seanmccu/kitroll/pull/28))
  - `kitroll status` shows what differs, what waits for an apply and what isn't saved ([#28](https://github.com/seanmccu/kitroll/pull/28))
  - `kitroll config` shows the settings and where each came from ([#20](https://github.com/seanmccu/kitroll/pull/20))
  - Every command leaves a log without values in `~/.kitroll/logs`, and `--verbose` shows it as it happens ([#20](https://github.com/seanmccu/kitroll/pull/20))
