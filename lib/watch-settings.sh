#!/usr/bin/env bash
# Finds the `defaults` keys behind a setting: change it while this watches, and it prints the
# kitroll track command for each key that changed.
set -euo pipefail
# shellcheck source=lib/common.sh
source "$(dirname "$0")/common.sh"

case ${1:-} in
  -h|--help)
    cat <<'EOF'
Usage: kitroll watch-settings

Reads your settings, waits while you change some in System Settings or an app, then prints a
kitroll track line for each setting that changed. It watches your own settings, the ones macOS
keeps for each Mac separately, and, with Full Disk Access, those of protected apps such as Safari.
EOF
    exit 0 ;;
  '') ;;
  *) echo "Usage: kitroll watch-settings" >&2; exit 2 ;;
esac

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

containers=1
if blocked com.apple.Safari; then containers=0; fi

snapshot() {
  mkdir -p "$1/currentHost"
  {
    echo NSGlobalDomain
    defaults domains | tr ',' '\n' | sed 's/^ *//'
    if ((containers)); then
      for dir in "$HOME"/Library/Containers/*/Data/Library/Preferences; do
        find "$dir" -maxdepth 1 -name '*.plist' -exec basename {} .plist \; 2>/dev/null
      done
    fi
  } | sort -u | while IFS= read -r domain; do
    [[ -n $domain ]] && defaults export "$domain" "$1/$domain.plist" 2>/dev/null || true
  done
  find "$HOME/Library/Preferences/ByHost" -maxdepth 1 -name '*.plist' -exec basename {} \; 2>/dev/null |
    sed -n 's/\.[0-9A-Fa-f-]*\.plist$//p' | sort -u |
    while IFS= read -r domain; do
      defaults -currentHost export "$domain" "$1/currentHost/$domain.plist" 2>/dev/null || true
    done
}

echo "Reading your settings..."
if ((!containers)); then
  echo "(Not watching protected apps such as Safari: to include them, $(full_disk_access).)"
fi
snapshot "$work/before"
read -r -p "Now change the settings you want to track, then press Return here. "
snapshot "$work/after"
plist watch "$work/before" "$work/after"
