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
