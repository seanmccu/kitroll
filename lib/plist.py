"""Property-list work for the macOS commands, run with the python3 that comes with the command
line tools (3.9 or later). Standard library only.

  extract KEY            stdin: a domain from `defaults export`. Prints KEY's value as an XML plist.
  fragment FILE          prints FILE's value as the XML that `defaults write` takes.
  dock-list              stdin: com.apple.dock. Prints the Dock's apps, one path a line.
  dock-array FILE        prints the persistent-apps value for the apps in FILE (a dock.txt).
  safari-extensions      prints id<TAB>on|off for each Safari extension Safari has a state for.
                         Exits 2 if Safari's folder can't be read (it needs Full Disk Access).
  watch BEFORE AFTER     compares two snapshots of `defaults export` files and prints a
                         kitroll track line for each setting that changed.
"""

import os
import plistlib
import re
import shlex
import sys
from urllib.parse import quote, unquote, urlparse

SPACERS = {"spacer-tile": "spacer", "small-spacer-tile": "small-spacer", "flex-spacer-tile": "flex-spacer"}


def dumps(value):
    return plistlib.dumps(value, fmt=plistlib.FMT_XML, sort_keys=True).decode()


def extract(key):
    data = plistlib.loads(sys.stdin.buffer.read())
    if key not in data:
        sys.exit(3)
    sys.stdout.write(dumps(data[key]))


def fragment(path):
    with open(path, "rb") as f:
        value = plistlib.load(f)
    lines = dumps(value).splitlines()
    # Drop the <?xml>, <!DOCTYPE> and <plist> lines around the value.
    start = next(i for i, line in enumerate(lines) if line.startswith("<plist")) + 1
    sys.stdout.write("\n".join(lines[start:-1]) + "\n")


def dock_list():
    dock = plistlib.loads(sys.stdin.buffer.read())
    for tile in dock.get("persistent-apps", []):
        kind = tile.get("tile-type")
        if kind in SPACERS:
            print(SPACERS[kind])
            continue
        url = tile.get("tile-data", {}).get("file-data", {}).get("_CFURLString", "")
        if url.startswith("file://"):
            print(unquote(urlparse(url).path).rstrip("/"))


def dock_array(path):
    tiles = []
    with open(path) as f:
        for line in f:
            line = line.split("#", 1)[0].strip()
            if not line:
                continue
            spacer = {v: k for k, v in SPACERS.items()}.get(line)
            if spacer:
                tiles.append({"tile-data": {}, "tile-type": spacer})
            elif os.path.exists(line):
                url = "file://" + quote(line) + "/"
                tiles.append({"tile-data": {"file-data": {"_CFURLString": url, "_CFURLStringType": 15}},
                              "tile-type": "file-tile"})
            else:
                print(f"kitroll: not in the Dock, it isn't installed: {line}", file=sys.stderr)
    lines = dumps(tiles).splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("<plist")) + 1
    sys.stdout.write("\n".join(lines[start:-1]) + "\n")


def safari_extensions():
    base = os.path.expanduser("~/Library/Containers/com.apple.Safari/Data/Library/Safari")
    try:
        os.listdir(base)
    except PermissionError:
        sys.exit(2)
    except FileNotFoundError:
        return
    for name in ("WebExtensions", "AppExtensions", "ContentBlockers"):
        path = os.path.join(base, name, "Extensions.plist")
        try:
            with open(path, "rb") as f:
                data = plistlib.load(f)
        except (OSError, plistlib.InvalidFileException):
            continue
        if not isinstance(data, dict):
            continue
        for key, state in data.items():
            # Keys look like "com.example.Extension (TEAMID)".
            ext = key.split(" (", 1)[0]
            if isinstance(state, dict) and isinstance(state.get("Enabled"), bool):
                print(f"{ext}\t{'on' if state['Enabled'] else 'off'}")


# Keys that change on their own: times, counters, window positions, caches. Case matters, so a
# key such as AccountName or ShowTime isn't caught by accident.
NOISE = re.compile(
    r"Date|Timestamp|stamp|Last[A-Z]|^last[A-Z]|last-|Recent|Cache|Analytics|Heartbeat|Migrat|UUID|GUID|mod-count"
    r"|^NSWindow|^NSSplitView|^NSToolbar|^NSNavPanel|^NSTableView|Window Frame|WindowFrame"
)
KINDS = {bool: "bool", int: "int", float: "float", str: "string"}


def watch(before, after):
    def load(path):
        try:
            with open(path, "rb") as f:
                return plistlib.load(f)
        except (OSError, plistlib.InvalidFileException, ValueError):
            return {}

    found = 0
    for host in ("", "currentHost"):
        folder = os.path.join(after, host)
        if not os.path.isdir(folder):
            continue
        for name in sorted(os.listdir(folder)):
            if not name.endswith(".plist"):
                continue
            domain = name[: -len(".plist")]
            old = load(os.path.join(before, host, name))
            new = load(os.path.join(after, host, name))
            for key in sorted(set(old) | set(new)):
                if old.get(key) == new.get(key) or NOISE.search(key):
                    continue
                found += 1
                where = f"[{'currentHost ' if host else ''}{domain}] {key}"
                if domain == "com.apple.dock" and key == "persistent-apps":
                    print("kitroll track dock   # the apps in the Dock changed")
                    continue
                if key not in new:
                    print(f"# {where} was removed: kitroll can't track a setting that isn't set")
                    continue
                value = new[key]
                kind = KINDS.get(type(value))
                if kind:
                    show = lambda v: str(v).lower() if isinstance(v, bool) else v
                    note = f"{show(old.get(key, 'unset'))} -> {show(value)}"
                else:
                    note = f"a {type(value).__name__} changed"
                flag = "--current-host " if host else ""
                print(f"kitroll track setting {flag}{shlex.quote(domain)} {shlex.quote(key)}   # {note}")
    if not found:
        print("No settings changed. Some settings live where kitroll can't follow them: see kitroll's README.")
    else:
        print("\nRun a line above to track that setting on this machine, or add --to macos for every Mac.")


def main():
    command, args = sys.argv[1], sys.argv[2:]
    if command == "extract":
        extract(args[0])
    elif command == "fragment":
        fragment(args[0])
    elif command == "dock-list":
        dock_list()
    elif command == "dock-array":
        dock_array(args[0])
    elif command == "safari-extensions":
        safari_extensions()
    elif command == "watch":
        watch(args[0], args[1])
    else:
        sys.exit(f"plist.py: unknown command {command}")


if __name__ == "__main__":
    main()
