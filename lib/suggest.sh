#!/usr/bin/env bash
# Looks over this Mac for what may be worth tracking and prints the commands to track it. It
# changes nothing: you choose which lines to run.
set -euo pipefail
# shellcheck source=lib/common.sh
source "$(dirname "$0")/common.sh"

usage() {
  cat <<'EOF'
Usage: kitroll suggest [--only settings|apps|files] [--machine NAME]

Prints a command for each thing on this Mac that may be worth tracking and isn't yet:
  settings   common macOS settings that differ from their defaults (the list is
             lib/macos-defaults.conf), and the settings of apps you installed
  apps       apps installed by hand that Homebrew could manage
  files      config files in your home folder, and the Dock if it isn't tracked

It changes nothing. Read each line before you run it: kitroll can tell a setting differs from
macOS's default, not whether you meant it, or whether every Mac should have it. kitroll track
puts it in this machine's folder; add --to macos for every Mac.
EOF
}

only='' machine=''
while (($#)); do
  case $1 in
    --only) only=${2:?--only needs settings, apps or files}; shift ;;
    --machine) machine=${2:?--machine needs a name}; shift ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
  esac
  shift
done
case $only in ''|settings|apps|files) ;; *) die "--only takes settings, apps or files, not $only" ;; esac
wants() { [[ -z $only || $only == "$1" ]]; }

use_repo
use_machine "$machine"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
export KITROLL_FDA
KITROLL_FDA=$(full_disk_access)

# What the repo already tracks, in any layer: domain<TAB>key, and file paths.
while IFS= read -r layer; do
  settings_list "$layer/settings.conf" | cut -f1,2
done < <(layers) > "$work/tracked"
files_list | cut -f2 > "$work/tracked-files"

# snapshot DOMAIN FOLDER: exports DOMAIN into FOLDER, or marks it .blocked if macOS won't let
# kitroll read it.
snapshot() {
  local domain=$1 path=$2/$1
  if [[ $domain == 'currentHost '* ]]; then path=$2/currentHost/${domain#currentHost }; fi
  mkdir -p "$(dirname "$path")"
  if blocked "$domain"; then
    : > "$path.blocked"
  else
    dflt "$domain" export - > "$path.plist" 2>/dev/null || rm -f "$path.plist"
  fi
}

# --- settings ----------------------------------------------------------------------------------

if wants settings; then
  echo "Checking settings..." >&2
  while IFS= read -r domain; do
    snapshot "$domain" "$work/settings"
  done < <(plist list-domains "$KITROLL/lib/macos-defaults.conf")
  plist suggest-settings "$KITROLL/lib/macos-defaults.conf" "$work/settings" "$work/tracked"

  # Apps' own settings, for the apps not from Apple.
  : > "$work/apps.tsv"
  for app in /Applications/*.app "$HOME"/Applications/*.app; do
    [[ -d $app ]] || continue
    id=$(defaults read "$app/Contents/Info" CFBundleIdentifier 2>/dev/null || true)
    [[ -n $id && $id != com.apple.* ]] || continue
    snapshot "$id" "$work/apps"
    printf '%s\t%s\n' "$id" "$(basename "$app" .app)" >> "$work/apps.tsv"
  done
  plist suggest-apps "$work/apps.tsv" "$work/apps" "$work/tracked"
  echo
fi

# --- apps --------------------------------------------------------------------------------------

if wants apps; then
  echo "Looking for Homebrew casks for the apps installed by hand..." >&2
  command -v brew >/dev/null || die "brew is missing: see https://brew.sh"
  lines=''
  while IFS= read -r name; do
    token=$(printf '%s' "$name" | tr '[:upper:]' '[:lower:]' | tr -s ' ' '-' | tr -cd 'a-z0-9.-')
    for cask in "$token" "$token-app"; do
      # Only a cask that installs an app of exactly this name.
      if brew info --cask --json=v2 "$cask" 2>/dev/null |
          jq -e --arg app "$name.app" '[.casks[].artifacts[] | .app? // empty | .[] | strings] | index($app)' >/dev/null; then
        lines+=$(printf '%-72s # %s' "brew install --cask --adopt $cask" "$name.app")$'\n'
        break
      fi
    done
  done < <(hand_installed_apps)
  if [[ -n $lines ]]; then
    echo "# Apps installed by hand that Homebrew could manage. --adopt keeps the app you have; if"
    echo "# Homebrew refuses because the versions differ, update the app first. Then run kitroll capture."
    printf '%s' "$lines"
    echo
  fi
fi

# --- files -------------------------------------------------------------------------------------

# Config files that many people keep. Paths are relative to the home folder.
KNOWN_FILES=(
  .zshrc .zprofile .zshenv .bashrc .bash_profile .profile .inputrc .editorconfig
  .gitconfig .gitignore_global .config/git/config .config/git/ignore
  .vimrc .config/nvim/init.lua .config/nvim/init.vim .tmux.conf .config/tmux/tmux.conf
  .config/starship.toml .config/fish/config.fish .config/ghostty/config .wezterm.lua
  .config/alacritty/alacritty.toml .config/kitty/kitty.conf .config/zed/settings.json
  .config/zed/keymap.json .config/karabiner/karabiner.json .hammerspoon/init.lua
  .aerospace.toml .config/aerospace/aerospace.toml .config/mise/config.toml .tool-versions
  .claude/settings.json .claude/CLAUDE.md
  'Library/Application Support/Code/User/settings.json'
  'Library/Application Support/Code/User/keybindings.json'
)
# Folders in the home folder that hold caches, packages or secrets, not settings.
SKIP_DIRS=' .Trash .cache .local .npm .cargo .rustup .gradle .m2 .vscode .cursor .docker .colima
  .orbstack .lima .kube .ssh .gnupg .aws .azure .oh-my-zsh .git .zsh_sessions .bun .deno .nvm
  .pyenv .rbenv .gem .yarn .pnpm-store .android .swiftpm .cocoapods .terraform.d .ollama .config '
# state_file NAME: succeeds if a file of this name is likely an app's state rather than settings.
state_file() {
  case $(printf '%s' "$1" | tr '[:upper:]' '[:lower:]') in
    *state*|*metrics*|*window*|*appdata*|*cache*|*history*|*telemetry*|*session*|*.lock) return 0 ;;
  esac
  return 1
}

config_files() {
  local dir
  printf '%s\n' "${KNOWN_FILES[@]}"
  {
    find "$HOME/.config" -maxdepth 3 -type f 2>/dev/null
    for dir in "$HOME"/.[!.]*/; do
      dir=${dir%/}
      [[ $SKIP_DIRS == *" $(basename "$dir") "* ]] && continue
      find "$dir" -maxdepth 1 -type f 2>/dev/null
    done
  } | grep -E '(config[^/]*|\.toml|\.conf|\.json|\.ya?ml|\.lua|rc)$' | sed "s|^$HOME/||"
}

if wants files; then
  echo "Looking for config files..." >&2
  lines=''
  while IFS= read -r rel; do
    file=$HOME/$rel
    [[ -f $file ]] || continue
    state_file "$(basename "$rel")" && continue
    denied "$rel" && continue
    grep -qxF -- "$rel" "$work/tracked-files" && continue
    (($(wc -c < "$file") <= 65536)) || continue
    [[ $(file -b --mime-encoding "$file") != binary ]] || continue
    count=$(wc -l < "$file" | tr -d ' ')
    if ((count == 1)); then count='1 line'; else count="$count lines"; fi
    lines+=$(printf '%-72s # %s' "kitroll track file ~/$(printf '%q' "$rel")" "$count")$'\n'
  done < <(config_files | awk '!seen[$0]++')
  if [[ -n $lines ]]; then
    echo "# Config files in your home folder. Read each before tracking it: kitroll refuses names that"
    echo "# look like secrets, but can't see inside a file. --to shared puts one on every machine."
    printf '%s' "$lines"
    echo
  fi
  if [[ -z $(dock_file) ]]; then
    echo "# The apps in the Dock"
    echo "kitroll track dock --to macos"
    echo
  fi
fi

echo "Nothing above is tracked yet. Run the lines you want, then kitroll capture." >&2
