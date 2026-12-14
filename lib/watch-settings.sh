#!/usr/bin/env bash
# Finds the `defaults` keys behind a setting: change it while this watches, and it prints the
# track.sh command for each key that changed.
set -euo pipefail
# shellcheck source=lib/common.sh
source "$(dirname "$0")/common.sh"

case ${1:-} in
  -h|--help) echo "Usage: kitroll watch-settings   (then change settings, then press Return)"; exit 0 ;;
  '') ;;
  *) echo "Usage: kitroll watch-settings" >&2; exit 2 ;;
esac

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

snapshot() {
  mkdir -p "$1"
  { echo NSGlobalDomain; defaults domains | tr ',' '\n' | sed 's/^ *//'; } | while IFS= read -r domain; do
    [[ -n $domain ]] && defaults export "$domain" "$1/$domain.plist" 2>/dev/null || true
  done
}

echo "Reading your settings..."
snapshot "$work/before"
read -r -p "Now change the settings you want to track, then press Return here. "
snapshot "$work/after"

/usr/bin/python3 -I - "$work/before" "$work/after" "$(dirname "$0")/track.sh" <<'EOF'
import os, plistlib, re, shlex, sys

before, after, track = sys.argv[1:4]
noise = re.compile(r"(Date|Time|stamp|Window|Frame|Count|count|Last|Recent|Cache|Analytics|Heartbeat|Version|Migrat|UUID)", re.I)
kinds = {bool: "bool", int: "int", float: "float", str: "string"}

def load(path):
    try:
        with open(path, "rb") as f:
            return plistlib.load(f)
    except (OSError, plistlib.InvalidFileException, ValueError):
        return {}

found = 0
for name in sorted(os.listdir(after)):
    domain = name[: -len(".plist")]
    old, new = load(os.path.join(before, name)), load(os.path.join(after, name))
    for key in sorted(set(old) | set(new)):
        if old.get(key) == new.get(key) or noise.search(key):
            continue
        value = new.get(key)
        kind = kinds.get(type(value))
        if key not in new:
            print(f"# [{domain}] {key} was removed: kitroll can't track a setting that isn't set")
        elif kind is None:
            print(f"# [{domain}] {key} changed, but it's a {type(value).__name__}: kitroll tracks only bool, int, float and string")
        else:
            was = old.get(key, "unset")
            print(f"{shlex.quote(track)} setting {shlex.quote(domain)} {shlex.quote(key)}   # {was} -> {value}")
        found += 1
if not found:
    print("No settings changed. Some settings live where this can't see them, such as System Settings > Privacy.")
else:
    print("\nRun a line above to track that setting on this machine, or add --to macos for every Mac.")
EOF
