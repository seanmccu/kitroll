#!/usr/bin/env bash
# End-to-end check of the macOS commands, on a throwaway settings repo and home folder. It writes
# one throwaway `defaults` domain and deletes it afterwards; it never touches apps.
set -euo pipefail

kitroll=$(cd "$(dirname "$0")/.." && pwd)/bin/kitroll
tmp=$(mktemp -d)
domain=dev.kitroll.smoke.$$
trap 'rm -rf "$tmp"; defaults delete "$domain" >/dev/null 2>&1 || true; defaults -currentHost delete "$domain" >/dev/null 2>&1 || true' EXIT
fails=0

check() {
  local what=$1; shift
  if "$@"; then echo "ok    $what"; else echo "FAIL  $what"; fails=$((fails + 1)); fi
}
# Runs kitroll from inside the settings repo, with the throwaway home folder.
k() { (cd "$tmp/repo" && HOME=$tmp/home "$kitroll" "$@" --machine test-mac); }

mkdir -p "$tmp/home/.config/app" "$tmp/home/.ssh"
echo one > "$tmp/home/.config/app/app.conf"
echo key > "$tmp/home/.ssh/id_ed25519"
defaults write "$domain" flag -bool true
defaults write "$domain" size -int 45
defaults write "$domain" 'Spaced Key' -string 'Clear Dark'
defaults write "$domain" view -dict iconSize 64 arrangeBy name
defaults -currentHost write "$domain" hostflag -bool true

"$kitroll" init "$tmp/repo" >/dev/null
check "init makes the layout" test -f "$tmp/repo/kitroll.conf" -a -f "$tmp/repo/.gitignore" -a -f "$tmp/repo/macos/Brewfile"
check "init makes a git repository" test -d "$tmp/repo/.git"
check "init leaves existing files alone" bash -c "echo mine > '$tmp/repo/README.md' && '$kitroll' init '$tmp/repo' >/dev/null && grep -qx mine '$tmp/repo/README.md'"

k track file '~/.config/app/app.conf' --to macos >/dev/null
check "track copies a file into its layer" grep -qx one "$tmp/repo/macos/files/.config/app/app.conf"
mkdir -p "$tmp/home/.parsec" && echo session > "$tmp/home/.parsec/user.bin"
check "track refuses Parsec's login" bash -c "! (cd '$tmp/repo' && HOME='$tmp/home' '$kitroll' track file '$tmp/home/.parsec/user.bin' --machine test-mac) 2>/dev/null"
check "track refuses a key file" bash -c "! (cd '$tmp/repo' && HOME='$tmp/home' '$kitroll' track file '$tmp/home/.ssh/id_ed25519' --machine test-mac) 2>/dev/null"
k track setting "$domain" flag --to macos >/dev/null
k track setting "$domain" size --to macos >/dev/null
k track setting "$domain" 'Spaced Key' >/dev/null
check "track writes a setting under its domain" grep -qx 'flag = bool true' "$tmp/repo/macos/settings.conf"
check "track keeps a domain's settings together" bash -c "grep -A2 -x '\\[$domain\\]' '$tmp/repo/macos/settings.conf' | grep -qx 'size = int 45'"
check "track defaults to this machine" grep -qx 'Spaced Key = string Clear Dark' "$tmp/repo/machines/test-mac/settings.conf"
check "the machine remembers its OS" grep -qx 'os = macos' "$tmp/repo/machines/test-mac/machine.conf"

echo two > "$tmp/home/.config/app/app.conf"
defaults write "$domain" flag -bool false
defaults write "$domain" 'Spaced Key' -string 'Basic'
k capture --only settings --no-pr >/dev/null
k capture --only files --no-pr >/dev/null
check "capture updates a shared setting" grep -qx 'flag = bool false' "$tmp/repo/macos/settings.conf"
check "capture updates a machine's setting" grep -qx 'Spaced Key = string Basic' "$tmp/repo/machines/test-mac/settings.conf"
check "capture keeps comments" grep -q '^# Settings for every Mac' "$tmp/repo/macos/settings.conf"
check "capture updates a tracked file" grep -qx two "$tmp/repo/macos/files/.config/app/app.conf"

echo three > "$tmp/home/.config/app/app.conf"
defaults write "$domain" flag -bool true
k apply --only settings --dry-run >/dev/null
k apply --only files --dry-run >/dev/null
check "a dry run changes no setting" test "$(defaults read "$domain" flag)" = 1
check "a dry run changes no file" grep -qx three "$tmp/home/.config/app/app.conf"
k apply --only settings >/dev/null
k apply --only files >/dev/null
check "apply writes a setting" test "$(defaults read "$domain" flag)" = 0
check "apply copies a file" grep -qx two "$tmp/home/.config/app/app.conf"
check "apply keeps the file it replaced" bash -c "grep -rqx three '$tmp/home/.kitroll-backup'"
check "apply again finds nothing to do" bash -c "(cd '$tmp/repo' && HOME='$tmp/home' '$kitroll' apply --only files --machine test-mac) | grep -q 'already matches'"

mkdir -p "$tmp/repo/machines/test-mac/files/.config/app"
echo four > "$tmp/repo/machines/test-mac/files/.config/app/app.conf"
k apply --only files >/dev/null
check "a machine's file wins over a shared one" grep -qx four "$tmp/home/.config/app/app.conf"

check "a folder that isn't a settings repo is refused" bash -c "! (cd '$tmp' && '$kitroll' apply --only files --machine test-mac) 2>/dev/null"
check "--repo finds the settings repo from anywhere" bash -c "cd / && HOME='$tmp/home' '$kitroll' --repo '$tmp/repo' apply --only files --machine test-mac --dry-run >/dev/null"

# --- per-Mac settings, lists and dictionaries ------------------------------------------------

k track setting --current-host "$domain" hostflag >/dev/null
k track setting "$domain" view --to macos >/dev/null
view=$tmp/repo/macos/settings/$domain/view.plist
check "track writes a per-Mac setting under currentHost" bash -c "grep -A1 -x '\\[currentHost $domain\\]' '$tmp/repo/machines/test-mac/settings.conf' | grep -qx 'hostflag = bool true'"
check "track writes a dictionary as plist" grep -qx 'view = plist' "$tmp/repo/macos/settings.conf"
check "track keeps a dictionary's value in its own file" grep -q '<string>64</string>' "$view"

defaults -currentHost write "$domain" hostflag -bool false
defaults write "$domain" view -dict iconSize 48 arrangeBy name
k capture --only settings --no-pr >/dev/null
check "capture updates a per-Mac setting" grep -qx 'hostflag = bool false' "$tmp/repo/machines/test-mac/settings.conf"
check "capture updates a dictionary" grep -q '<string>48</string>' "$view"

defaults -currentHost write "$domain" hostflag -bool true
defaults write "$domain" view -dict iconSize 16
k apply --only settings >/dev/null
check "apply writes a per-Mac setting" test "$(defaults -currentHost read "$domain" hostflag)" = 0
check "apply writes a dictionary" bash -c "defaults read '$domain' view | grep -q 'iconSize = 48'"
check "apply again finds no setting to change" bash -c "(cd '$tmp/repo' && '$kitroll' apply --only settings --machine test-mac) | grep -q 'already matches'"

# --- the Dock, watch-settings and protected apps, without touching the real ones ----------------

plistpy=$(dirname "$kitroll")/../lib/plist.py
python3 - "$tmp/dock.plist" <<'EOF'
import plistlib, sys
tile = lambda url: {"tile-type": "file-tile", "tile-data": {"book": b"x", "file-data": {"_CFURLString": url, "_CFURLStringType": 15}}}
dock = {"persistent-apps": [tile("file:///System/Applications/Mail.app/"), {"tile-type": "spacer-tile", "tile-data": {}},
                            tile("file:///System/Applications/App%20Store.app/")]}
plistlib.dump(dock, open(sys.argv[1], "wb"))
EOF
/usr/bin/python3 -I "$plistpy" dock-list < "$tmp/dock.plist" > "$tmp/dock.txt"
check "the Dock's apps read as paths" test "$(tr '\n' '|' < "$tmp/dock.txt")" = '/System/Applications/Mail.app|spacer|/System/Applications/App Store.app|'
echo '/Applications/Not Installed.app' >> "$tmp/dock.txt"
/usr/bin/python3 -I "$plistpy" dock-array "$tmp/dock.txt" > "$tmp/dock-array.xml" 2>/dev/null
check "the Dock list writes back, without apps that aren't installed" bash -c "grep -c '<string>file-tile</string>' '$tmp/dock-array.xml' | grep -qx 2 && grep -q 'App%20Store.app/' '$tmp/dock-array.xml' && ! grep -q 'Not' '$tmp/dock-array.xml'"

mkdir -p "$tmp/before/currentHost" "$tmp/after/currentHost"
python3 - "$tmp" <<'EOF'
import plistlib, sys
t = sys.argv[1]
plistlib.dump({"autohide": False, "lastShowTime": 1}, open(f"{t}/before/com.example.dock.plist", "wb"))
plistlib.dump({"autohide": True, "lastShowTime": 2, "panes": {"a": 1}}, open(f"{t}/after/com.example.dock.plist", "wb"))
plistlib.dump({"Battery": 2}, open(f"{t}/after/currentHost/com.example.cc.plist", "wb"))
EOF
/usr/bin/python3 -I "$plistpy" watch "$tmp/before" "$tmp/after" > "$tmp/watch.txt"
check "watch-settings suggests a changed setting" grep -q '^kitroll track setting com.example.dock autohide ' "$tmp/watch.txt"
check "watch-settings suggests a changed dictionary" grep -q '^kitroll track setting com.example.dock panes ' "$tmp/watch.txt"
check "watch-settings suggests a per-Mac setting" grep -q '^kitroll track setting --current-host com.example.cc Battery ' "$tmp/watch.txt"
check "watch-settings skips noise" bash -c "! grep -q lastShowTime '$tmp/watch.txt'"

# --- suggest ----------------------------------------------------------------------------------

mkdir -p "$tmp/snap/currentHost" "$tmp/apps"
cat > "$tmp/list.conf" <<'EOF'
[com.example.finder]
ShowPathbar = bool false  # Show the path bar
ShowSidebar = bool true  # Show the sidebar
Style = string icnv  # Default view
location = string -  # Where screenshots go
speed = float ?  # Tracking speed
Tracked = bool false  # Already tracked
Unset = bool false  # Not set here

[currentHost com.example.cc]
Battery = bool false  # Battery percentage

[com.example.locked]
Hidden = bool false  # In a protected app
EOF
python3 - "$tmp" <<'EOF'
import plistlib, sys
t = sys.argv[1]
plistlib.dump({"ShowPathbar": True, "ShowSidebar": 1, "Style": "icnv", "location": "~/Shots", "speed": 2.5,
               "Tracked": True}, open(f"{t}/snap/com.example.finder.plist", "wb"))
plistlib.dump({"Battery": True}, open(f"{t}/snap/currentHost/com.example.cc.plist", "wb"))
open(f"{t}/snap/com.example.locked.blocked", "w").close()
plistlib.dump({"launchAtLogin": True, "delay": 3, "SUEnableAutomaticChecks": True, "NSWindow Frame x": "1",
               "licenseKey": "x", "theme": "dark"}, open(f"{t}/apps/com.example.small.plist", "wb"))
plistlib.dump({f"option{i}": i for i in range(40)}, open(f"{t}/apps/com.example.big.plist", "wb"))
open(f"{t}/apps/com.example.sandboxed.blocked", "w").close()
EOF
printf 'com.example.finder\tTracked\n' > "$tmp/tracked"
printf 'com.example.small\tSmall\ncom.example.big\tBig\ncom.example.sandboxed\tSandboxed\n' > "$tmp/apps.tsv"
/usr/bin/python3 -I "$plistpy" suggest-settings "$tmp/list.conf" "$tmp/snap" "$tmp/tracked" > "$tmp/suggest.txt"
/usr/bin/python3 -I "$plistpy" suggest-apps "$tmp/apps.tsv" "$tmp/apps" "$tmp/tracked" >> "$tmp/suggest.txt"
check "suggest lists a setting that differs from its default" grep -q '^kitroll track setting com.example.finder ShowPathbar .*now true; default false' "$tmp/suggest.txt"
check "suggest skips a setting at its default" bash -c "! grep -qE ' (ShowSidebar|Style) ' '$tmp/suggest.txt'"
check "suggest lists a setting macOS leaves unset" grep -q ' location .*macOS leaves it unset' "$tmp/suggest.txt"
check "suggest lists a setting whose default isn't known" grep -q ' speed .*now 2.5; default not known' "$tmp/suggest.txt"
check "suggest skips a tracked or unset setting" bash -c "! grep -qE ' (Tracked|Unset) ' '$tmp/suggest.txt'"
check "suggest lists a per-Mac setting" grep -q '^kitroll track setting --current-host com.example.cc Battery ' "$tmp/suggest.txt"
check "suggest names a protected domain it couldn't read" grep -q 'Not checked: 1 settings in \[com.example.locked\]' "$tmp/suggest.txt"
check "suggest lists an app's settings" bash -c "grep -q ' com.example.small launchAtLogin ' '$tmp/suggest.txt' && grep -q ' com.example.small delay .*# 3$' '$tmp/suggest.txt'"
check "suggest shows no app string's value" grep -q ' com.example.small theme .*# a string$' "$tmp/suggest.txt"
check "suggest skips an app's own state and private keys" bash -c "! grep -qE 'SUEnable|NSWindow|licenseKey' '$tmp/suggest.txt'"
check "suggest sums up an app with many settings" grep -q '# Big (com.example.big): 40 settings, too many' "$tmp/suggest.txt"
check "suggest names a protected app" grep -q 'read their settings: Sandboxed\.' "$tmp/suggest.txt"

echo '[user]' > "$tmp/home/.gitconfig"
mkdir -p "$tmp/home/.someapp"
echo 'a = 1' > "$tmp/home/.someapp/config.toml"
echo '{}' > "$tmp/home/.someapp/state.json"
echo '{}' > "$tmp/home/.someapp/token.json"
printf 'bin\0ary' > "$tmp/home/.someapp/blob.conf"
k suggest --only files > "$tmp/suggest-files.txt" 2>/dev/null
check "suggest lists a common config file" grep -q '^kitroll track file ~/.gitconfig ' "$tmp/suggest-files.txt"
check "suggest lists an app's config file" grep -q '^kitroll track file ~/.someapp/config.toml ' "$tmp/suggest-files.txt"
check "suggest skips a tracked file" bash -c "! grep -qF '.config/app/app.conf' '$tmp/suggest-files.txt'"
check "suggest skips state, secrets and binary files" bash -c "! grep -qE 'state.json|token.json|blob.conf' '$tmp/suggest-files.txt'"
check "suggest offers the Dock when it isn't tracked" grep -qx 'kitroll track dock --to macos' "$tmp/suggest-files.txt"

# shellcheck source=lib/common.sh
if (source "$(dirname "$kitroll")/../lib/common.sh" && blocked com.apple.Safari); then
  check "a protected app's setting is refused with a way out" bash -c "(cd '$tmp/repo' && '$kitroll' track setting com.apple.Safari ShowFullURLInSmartSearchField --machine test-mac) 2>&1 | grep -q 'Full Disk Access'"
else
  echo "skip  a protected app's setting is refused (this Mac can read Safari's settings)"
fi

if ((fails)); then echo "$fails failed"; exit 1; fi
echo "All passed."
