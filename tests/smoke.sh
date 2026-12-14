#!/usr/bin/env bash
# End-to-end check of the macOS commands, on a throwaway settings repo and home folder. It writes
# one throwaway `defaults` domain and deletes it afterwards; it never touches apps.
set -euo pipefail

kitroll=$(cd "$(dirname "$0")/.." && pwd)/bin/kitroll
tmp=$(mktemp -d)
domain=dev.kitroll.smoke.$$
trap 'rm -rf "$tmp"; defaults delete "$domain" >/dev/null 2>&1 || true' EXIT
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

"$kitroll" init "$tmp/repo" >/dev/null
check "init makes the layout" test -f "$tmp/repo/kitroll.conf" -a -f "$tmp/repo/.gitignore" -a -f "$tmp/repo/macos/Brewfile"
check "init makes a git repository" test -d "$tmp/repo/.git"
check "init leaves existing files alone" bash -c "echo mine > '$tmp/repo/README.md' && '$kitroll' init '$tmp/repo' >/dev/null && grep -qx mine '$tmp/repo/README.md'"

k track file '~/.config/app/app.conf' --to macos >/dev/null
check "track copies a file into its layer" grep -qx one "$tmp/repo/macos/files/.config/app/app.conf"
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

if ((fails)); then echo "$fails failed"; exit 1; fi
echo "All passed."
