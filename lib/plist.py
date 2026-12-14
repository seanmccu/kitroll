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
  list-domains LIST      prints each domain in LIST (macos-defaults.conf), one a line.
  suggest-settings LIST SNAPSHOT TRACKED
                         prints a kitroll track line for each setting in LIST that is set in
                         SNAPSHOT (`defaults export` files, DOMAIN.blocked for one macOS won't
                         let kitroll read) to something other than its default, unless TRACKED
                         (domain<TAB>key lines) has it.
  suggest-apps APPS SNAPSHOT TRACKED
                         the same for the settings of the apps in APPS (id<TAB>name lines).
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
    load = load_plist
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


def load_plist(path):
    try:
        with open(path, "rb") as f:
            data = plistlib.load(f)
    except (OSError, plistlib.InvalidFileException, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def snapshot_path(folder, domain):
    if domain.startswith("currentHost "):
        return os.path.join(folder, "currentHost", domain[len("currentHost "):])
    return os.path.join(folder, domain)


def load_tracked(path):
    with open(path) as f:
        return {tuple(line.rstrip("\n").split("\t", 1)) for line in f if "\t" in line}


def read_list(path):
    """Yields (domain, key, type, default, about) for each line of a macos-defaults.conf."""
    domain = None
    with open(path) as f:
        for line in f:
            line = line.rstrip("\n")
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            header = re.fullmatch(r"\[(.+)\]", line.strip())
            if header:
                domain = header.group(1)
                continue
            body, _, about = line.partition("  # ")
            key, _, rest = body.partition(" = ")
            kind, _, default = rest.strip().partition(" ")
            yield domain, key.strip(), kind, default.strip(), about.strip()


def show(value):
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, (int, float, str)):
        return str(value)
    return {dict: "a dictionary", list: "a list", bytes: "data"}.get(type(value), type(value).__name__)


def same(value, kind, default):
    if kind == "bool" and isinstance(value, (bool, int)):
        return bool(value) == (default == "true")
    if kind in ("int", "float") and isinstance(value, (int, float)):
        try:
            return float(value) == float(default)
        except ValueError:
            return False
    if kind == "string" and isinstance(value, str):
        return value == default
    return False


def track_line(domain, key):
    flag = ""
    if domain.startswith("currentHost "):
        flag, domain = "--current-host ", domain[len("currentHost "):]
    return f"kitroll track setting {flag}{shlex.quote(domain)} {shlex.quote(key)}"


def list_domains(path):
    seen = []
    for domain, *_ in read_list(path):
        if domain not in seen:
            seen.append(domain)
    print("\n".join(seen))


def suggest_settings(path, snapshot, tracked_path):
    tracked = load_tracked(tracked_path)
    lines, blocked = [], {}
    for domain, key, kind, default, about in read_list(path):
        if (domain, key) in tracked:
            continue
        where = snapshot_path(snapshot, domain)
        if os.path.exists(where + ".blocked"):
            blocked[domain] = blocked.get(domain, 0) + 1
            continue
        data = load_plist(where + ".plist")
        if key not in data:
            continue
        value = data[key]
        if default == "-":
            note = "macOS leaves it unset"
        elif default == "?":
            note = "default not known"
        elif same(value, kind, default):
            continue
        else:
            note = f"default {default}"
        lines.append(f"{track_line(domain, key):<72} # {about} (now {show(value)}; {note})")
    if lines:
        print("# Settings that differ from macOS's defaults")
        print("\n".join(lines))
    for domain, count in blocked.items():
        reason = os.environ.get("KITROLL_FDA", "it needs Full Disk Access")
        print(f"# Not checked: {count} settings in [{domain}], which macOS won't let kitroll read.")
        print(f"# To check them, {reason}.")
    return bool(lines)


# Keys in an app's domain that are its own state rather than a choice you made: update checks,
# AppKit's window and panel state, first-run flags, versions.
APP_NOISE = re.compile(
    r"^SU[A-Z]|^NS|^Apple[A-Z]|^com\.apple\.|^MSAppCenter|^WebKit|HasSeen|HasShown|DidShow|Onboard"
    r"|FirstRun|FirstLaunch|LaunchCount|RunCount|Version$|version$|BuildNumber|^Squirrel|cached|Window|DidSet"
)
# Key names that may hold a secret or something personal. Never suggested.
PRIVATE = re.compile(
    r"token|secret|passw|credential|licen|serial|auth|session|cookie|e-?mail|account|api.?key"
    r"|private|user.?name|purchase|receipt|device.?id|identifier",
    re.IGNORECASE,
)
MOST_KEYS = 15


def suggest_apps(apps_path, snapshot, tracked_path):
    tracked = load_tracked(tracked_path)
    found, protected = False, []
    with open(apps_path) as f:
        apps = [line.rstrip("\n").split("\t", 1) for line in f if "\t" in line]
    for app_id, name in apps:
        where = os.path.join(snapshot, app_id)
        if os.path.exists(where + ".blocked"):
            protected.append(name)
            continue
        data = load_plist(where + ".plist")
        keys = [k for k in sorted(data) if not NOISE.search(k) and not APP_NOISE.search(k)]
        private = [k for k in keys if PRIVATE.search(k)]
        keys = [k for k in keys if k not in private and (app_id, k) not in tracked]
        if not keys:
            continue
        found = True
        if len(keys) > MOST_KEYS:
            print(f"\n# {name} ({app_id}): {len(keys)} settings, too many to pick from here. The app's own")
            print("# export or sync may serve better; to find the ones you changed, use kitroll watch-settings.")
            continue
        print(f"\n# {name} ({app_id})")
        for key in keys:
            value = data[key]
            # Only numbers and switches: a string may be a path, a name or an address.
            note = "a string" if isinstance(value, str) else show(value)
            print(f"{track_line(app_id, key):<72} # {note}")
        if private:
            print(f"# (and {len(private)} that may hold a secret or personal detail, left out)")
    if protected:
        reason = os.environ.get("KITROLL_FDA", "it needs Full Disk Access")
        print(f"\n# Not checked, macOS won't let kitroll read their settings: {', '.join(protected)}.")
        print(f"# To check them, {reason}.")
    return found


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
    elif command == "list-domains":
        list_domains(args[0])
    elif command == "suggest-settings":
        suggest_settings(*args[:3])
    elif command == "suggest-apps":
        suggest_apps(*args[:3])
    else:
        sys.exit(f"plist.py: unknown command {command}")


if __name__ == "__main__":
    main()
