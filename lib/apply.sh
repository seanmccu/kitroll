#!/usr/bin/env bash
# Sets this Mac up from your settings repo: apps, then settings, then files.
set -euo pipefail
# shellcheck source=lib/common.sh
source "$(dirname "$0")/common.sh"

usage() {
  cat <<'EOF'
Usage: kitroll apply [--machine NAME] [--dry-run] [--only apps|settings|files]

Sets this Mac up from your settings repo, each layer in turn (shared, macos, then machines/NAME, the most
specific winning):
  apps       installs what macos/Brewfile and machines/NAME/Brewfile list (never upgrades or
             removes anything)
  settings   writes each setting in macos/settings.conf and machines/NAME/settings.conf, and
             the Dock's apps if a dock.txt tracks them
  files      copies each file under shared/files, macos/files and machines/NAME/files into the
             home folder; a file it replaces is kept in ~/.kitroll-backup first

Safe to run again: it changes only what differs.

  --machine NAME   this machine's folder in machines/ (asked the first time, then remembered)
  --dry-run        show what would change, change nothing
  --only PART      apply one part: apps, settings or files
EOF
}

machine='' dry=0 only=''
while (($#)); do
  case $1 in
    --machine) machine=${2:?--machine needs a name}; shift ;;
    --dry-run) dry=1 ;;
    --only) only=${2:?--only needs apps, settings or files}; shift ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
  esac
  shift
done
case $only in ''|apps|settings|files) ;; *) die "--only takes apps, settings or files, not $only" ;; esac
wants() { [[ -z $only || $only == "$1" ]]; }

use_repo
use_machine "$machine"
[[ -d $MACHINE_DIR ]] || echo "No machines/$MACHINE yet: applying the shared layers only."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

if wants apps; then
  echo "== Apps"
  command -v brew >/dev/null ||
    die 'Homebrew is missing. Install it from https://brew.sh, then run this again.'
  cat "$REPO/macos/Brewfile" > "$work/Brewfile"
  if [[ -f $MACHINE_DIR/Brewfile ]]; then cat "$MACHINE_DIR/Brewfile" >> "$work/Brewfile"; fi
  if brew bundle check --file="$work/Brewfile" --no-upgrade >/dev/null 2>&1; then
    echo "Everything is installed."
  elif ((dry)); then
    brew bundle check --file="$work/Brewfile" --no-upgrade --verbose || true
  else
    # The App Store needs you signed in for mas lines; Homebrew asks for your password for some casks.
    brew bundle install --file="$work/Brewfile" --no-upgrade
  fi
  if [[ -f $MACHINE_DIR/other-apps.txt ]]; then
    echo "Install these by hand (machines/$MACHINE/other-apps.txt):"
    grep -v -e '^#' -e '^$' "$MACHINE_DIR/other-apps.txt" | sed 's/^/  /'
  fi

  # Safari extensions to turn on: those marked on or ? in any layer, less those already on.
  layers | while IFS= read -r layer; do
    [[ -f $layer/safari-extensions.txt ]] && grep -v -e '^#' -e '^[[:space:]]*$' "$layer/safari-extensions.txt"
  done | awk '$1 != "off" { $1 = ""; sub(/^ +/, ""); print }' | sort -u > "$work/want-extensions" || true
  if [[ -s $work/want-extensions ]]; then
    safari_extensions | cut -f1 > "$work/installed-extensions"
    known=1
    plist safari-extensions > "$work/states" 2>/dev/null || known=0
    awk -F'\t' '$2 == "on" { print $1 }' "$work/states" > "$work/on-extensions"
    : > "$work/todo"
    while read -r id app; do
      app=${app#(}
      app=${app%)}
      if ! grep -qxF -- "$id" "$work/installed-extensions"; then
        echo "  $app: install the app first, then turn on $id" >> "$work/todo"
      elif ! grep -qxF -- "$id" "$work/on-extensions"; then
        echo "  $app ($id)" >> "$work/todo"
      fi
    done < "$work/want-extensions"
    if [[ -s $work/todo ]]; then
      echo "Turn these on in Safari > Settings > Extensions (only you can):"
      cat "$work/todo"
      if ((!known)); then echo "  (Some may be on already: to let kitroll check, $(full_disk_access).)"; fi
    fi
  fi
fi

if wants settings; then
  echo "== Settings"
  changed=0 skipped=0
  while IFS=$'\t' read -r domain key type layer value; do
    if blocked "$domain"; then
      echo "[$domain] $key: skipped, macOS won't let kitroll read or write it"
      skipped=1
      continue
    fi
    now=$(setting_now "$domain" "$key")
    if [[ $type == plist ]]; then
      wanted=$(plist_file "$layer" "$domain" "$key")
      [[ -f $wanted ]] || die "${wanted#"$REPO"/} is missing: run kitroll capture on a Mac that has [$domain] $key"
      if [[ ${now%%$'\t'*} == plist ]] && setting_plist "$domain" "$key" > "$work/now.plist" &&
        cmp -s "$work/now.plist" "$wanted"; then
        continue
      fi
      printf '[%s] %s: set to %s\n' "$domain" "$key" "${wanted#"$REPO"/}"
      changed=1
      ((dry)) || setting_write "$domain" "$key" plist '' "$wanted"
      continue
    fi
    [[ $now == "$type"$'\t'"$value" ]] && continue
    printf '[%s] %s: %s -> %s %s\n' "$domain" "$key" "${now:-unset}" "$type" "$value" | tr '\t' ' '
    changed=1
    ((dry)) || setting_write "$domain" "$key" "$type" "$value"
  # In order, so a machine's own line wins.
  done < <({ settings_list "$REPO/macos/settings.conf"; settings_list "$MACHINE_DIR/settings.conf"; } | awk -F'\t' '{ last[$1 FS $2] = $0; order[NR] = $1 FS $2 }
    END { for (i = 1; i <= NR; i++) if (!(order[i] in done)) { done[order[i]]; print last[order[i]] } }')

  dock=$(dock_file)
  if [[ -n $dock ]]; then
    grep -v -e '^#' -e '^[[:space:]]*$' "$dock" > "$work/dock-wanted" || true
    dock_now > "$work/dock-now"
    if ! cmp -s "$work/dock-wanted" "$work/dock-now"; then
      echo "The Dock's apps: set to ${dock#"$REPO"/}"
      changed=1
      ((dry)) || defaults write com.apple.dock persistent-apps "$(plist dock-array "$dock")"
    fi
  fi

  if ((!changed)); then
    echo "Every setting already matches."
  elif ((!dry)); then
    killall Dock Finder SystemUIServer ControlCenter 2>/dev/null || true
    echo "Some settings take effect only after you sign out and back in."
  fi
  if ((skipped)); then echo "To set the ones skipped, $(full_disk_access)."; fi
fi

if wants files; then
  echo "== Files"
  backup=$HOME/.kitroll-backup/$(date +%Y-%m-%d-%H%M%S)
  changed=0
  while IFS=$'\t' read -r layer rel; do
    denied "$rel" && die "${layer#"$REPO"/}/files/$rel may hold a secret: remove it from your settings repo"
    cmp -s "$layer/files/$rel" "$HOME/$rel" && continue
    changed=1
    echo "~/$rel (from ${layer#"$REPO"/})"
    ((dry)) && continue
    if [[ -e $HOME/$rel ]]; then
      mkdir -p "$(dirname "$backup/$rel")"
      cp -p "$HOME/$rel" "$backup/$rel"
    fi
    mkdir -p "$(dirname "$HOME/$rel")"
    cp "$layer/files/$rel" "$HOME/$rel"
  done < <(files_list)
  if ((!changed)); then echo "Every file already matches."
  elif ((!dry)) && [[ -d $backup ]]; then echo "The files it replaced are in $backup"; fi
fi

if ((dry)); then echo "Dry run: nothing was changed."; fi
