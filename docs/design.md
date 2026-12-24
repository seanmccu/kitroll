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
