# My machines

How my machines are set up: apps, settings and config files, kept by
[kitroll](https://github.com/seanmccu/kitroll). **This repository stays private.**

- `kitroll capture` records the machine you're on and opens a pull request.
- `kitroll apply --dry-run` shows what setting a machine up would change; `kitroll apply` does it.
- `kitroll suggest` lists what on a Mac may be worth tracking, `kitroll track` adds a file or a
  setting, and `kitroll watch-settings` finds a setting's key.

The folders, from least to most specific (the most specific wins):

- `shared/`: every machine
- `macos/`, `windows/`: every Mac, every Windows PC
- `machines/<name>/`: one machine, only where it differs
