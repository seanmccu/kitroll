#!/usr/bin/env bash
# Records this Mac's apps, settings and tracked files in your settings repo, then opens a pull request.
set -euo pipefail
# shellcheck source=lib/common.sh
source "$(dirname "$0")/common.sh"

usage() {
  cat <<'EOF'
Usage: kitroll capture [--machine NAME] [--only apps|settings|files] [--no-pr]

Records this Mac in your settings repo:
  apps       everything Homebrew and the App Store installed, in machines/NAME/Brewfile
             (less what macos/Brewfile already lists), apps installed by hand in
             machines/NAME/other-apps.txt, and Safari extensions in
             machines/NAME/safari-extensions.txt
  settings   the current value of each setting in macos/settings.conf and
             machines/NAME/settings.conf, and the Dock's apps if a dock.txt tracks them
  files      the current copy of each file under shared/files, macos/files and
             machines/NAME/files

Then commits on a new branch (or the current one, if it isn't main), checks the commit for
secrets with gitleaks, pushes, and opens a pull request.

  --machine NAME   this machine's folder in machines/ (asked the first time, then remembered)
  --only PART      record one part: apps, settings or files
  --no-pr          write the files only: no branch, commit or pull request
EOF
}

machine='' pr=1 only=''
while (($#)); do
  case $1 in
    --machine) machine=${2:?--machine needs a name}; shift ;;
    --only) only=${2:?--only needs apps, settings or files}; shift ;;
    --no-pr) pr=0 ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
  esac
  shift
done

case $only in ''|apps|settings|files) ;; *) die "--only takes apps, settings or files, not $only" ;; esac
wants() { [[ -z $only || $only == "$1" ]]; }

if wants apps; then
  for tool in brew mas jq; do
    command -v "$tool" >/dev/null || die "$tool is missing: run kitroll apply --only apps, or brew install $tool"
  done
fi
if ((pr)); then
  for tool in git gh gitleaks; do
    command -v "$tool" >/dev/null || die "$tool is missing: brew install $tool"
  done
fi

use_repo
use_machine "$machine"
cd "$REPO"
today=$(date +%Y-%m-%d)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
notes=$work/notes
: > "$notes"
note() { printf -- '- %s\n' "$*" >> "$notes"; }

new_branch=''
if ((pr)); then
  branch=$(git branch --show-current)
  if [[ $branch == main ]]; then
    git pull --ff-only --quiet origin main
    branch=capture/$MACHINE-$(date +%Y-%m-%d-%H%M)
    git switch --quiet --create "$branch"
    new_branch=$branch
  fi
fi

mkdir -p "$MACHINE_DIR"
[[ -f $MACHINE_DIR/machine.conf ]] || printf 'os = macos\n' > "$MACHINE_DIR/machine.conf"

# --- apps --------------------------------------------------------------------------------------

if wants apps; then
  echo "Recording apps"
  brew bundle dump --file="$work/Brewfile" --force
  brewfile_entries macos/Brewfile | sort -u > "$work/shared"
  brewfile_entries "$work/Brewfile" | sort -u > "$work/here"
  {
    echo "# Apps on $MACHINE beyond macos/Brewfile. kitroll capture rewrites this file from what is"
    echo "# installed: move a line to macos/Brewfile when every Mac should have it."
    echo
    described=''
    while IFS= read -r line; do
      if [[ $line == '#'* ]]; then described=$line; continue; fi
      entry=$(printf '%s\n' "$line" | sed -e 's/[[:space:]]*#.*$//')
      if [[ -n $entry ]] && ! grep -qxF -- "$entry" "$work/shared"; then
        if [[ -n $described ]]; then printf '%s\n' "$described"; fi
        printf '%s\n' "$line"
      fi
      described=''
    done < "$work/Brewfile"
  } > "$MACHINE_DIR/Brewfile"
  while IFS= read -r entry; do
    note "In macos/Brewfile but not installed here: \`$entry\`"
  done < <(comm -23 "$work/shared" "$work/here")

  brew info --cask --installed --json=v2 | jq -r '.casks[].artifacts[] | .app? // empty | .[] | strings' > "$work/cask-apps"
  : > "$work/other-apps"
  for app in /Applications/*.app; do
    [[ -d $app ]] || continue
    name=$(basename "$app")
    [[ -d $app/Contents/_MASReceipt ]] && continue
    grep -qxF -- "$name" "$work/cask-apps" && continue
    id=$(defaults read "$app/Contents/Info" CFBundleIdentifier 2>/dev/null || true)
    [[ $id == com.apple.* ]] && continue
    echo "${name%.app}" >> "$work/other-apps"
  done
  if [[ -s $work/other-apps ]]; then
    {
      echo "# Apps in /Applications on $MACHINE that no Brewfile installs: they were downloaded by hand."
      echo "# kitroll capture rewrites this file. To have Homebrew manage one, find its cask with"
      echo "# brew search --cask NAME, then brew install --cask --adopt CASK, and capture again."
      echo
      cat "$work/other-apps"
    } > "$MACHINE_DIR/other-apps.txt"
    note "$(wc -l < "$work/other-apps" | tr -d ' ') apps were installed by hand: see \`machines/$MACHINE/other-apps.txt\`"
  else
    rm -f "$MACHINE_DIR/other-apps.txt"
  fi

  safari_extensions > "$work/extensions"
  if [[ -s $work/extensions ]]; then
    states=$work/states
    if plist safari-extensions > "$states" 2>/dev/null; then readable=1; else readable=0; : > "$states"; fi
    {
      echo "# Safari extensions on $MACHINE: on, off, or ? when kitroll couldn't read Safari's settings."
      echo "# kitroll capture rewrites this file. kitroll apply lists the ones to turn on in"
      echo "# Safari > Settings > Extensions, since only you can turn an extension on."
      echo
      while IFS=$'\t' read -r id app; do
        state=$(awk -F'\t' -v id="$id" '$1 == id { print $2; exit }' "$states")
        if ((readable)); then state=${state:-off}; else state='?'; fi
        printf '%-3s  %s  (%s)\n' "$state" "$id" "$app"
      done < "$work/extensions"
    } > "$MACHINE_DIR/safari-extensions.txt"
    if ((!readable)); then
      note "Safari extensions are listed without whether each is on: $(full_disk_access)"
    elif [[ ! -s $states ]]; then
      note "Couldn't tell which Safari extensions are on: Safari's files weren't where kitroll looks"
    fi
  else
    rm -f "$MACHINE_DIR/safari-extensions.txt"
  fi
fi

# --- settings ----------------------------------------------------------------------------------

if wants settings; then
  echo "Recording settings"
  : > "$work/claimed"
  # Most specific first, so a machine's own line wins over the one in macos/.
  for file in "$MACHINE_DIR/settings.conf" "$REPO/macos/settings.conf"; do
    [[ -f $file ]] || continue
    layer=$(dirname "$file")
    domain=''
    while IFS= read -r line || [[ -n $line ]]; do
      line=${line%$'\r'}
      if [[ $line =~ ^[[:space:]]*(#|$) ]]; then printf '%s\n' "$line"; continue; fi
      if [[ $line =~ ^\[(.+)\]$ ]]; then domain=${BASH_REMATCH[1]}; printf '%s\n' "$line"; continue; fi
      if [[ $line != *' = '* || -z $domain ]]; then die "${file#"$REPO"/}: expected 'key = type value' under a [domain]: $line"; fi
      key=${line%% = *}
      indent=${key%%[![:space:]]*}
      key=${key#"$indent"}
      if grep -qxF -- "$domain"$'\t'"$key" "$work/claimed"; then printf '%s\n' "$line"; continue; fi
      printf '%s\t%s\n' "$domain" "$key" >> "$work/claimed"
      if blocked "$domain"; then
        note "Can't read [$domain] $key, left as it was: $(full_disk_access)"
        printf '%s\n' "$line"
        continue
      fi
      now=$(setting_now "$domain" "$key")
      if [[ -z $now ]]; then
        note "Not set here, left as it was: [$domain] $key"
        printf '%s\n' "$line"
        continue
      fi
      type=${now%%$'\t'*} value=${now#*$'\t'}
      if [[ $type == plist ]]; then
        target=$(plist_file "$layer" "$domain" "$key")
        setting_plist "$domain" "$key" > "$work/value.plist"
        if ! cmp -s "$work/value.plist" "$target"; then
          mkdir -p "$(dirname "$target")"
          cp "$work/value.plist" "$target"
        fi
      fi
      printf '%s%s = %s%s\n' "$indent" "$key" "$type" "${value:+ $value}"
    done < "$file" > "$work/settings.conf"
    cmp -s "$work/settings.conf" "$file" || cp "$work/settings.conf" "$file"
  done

  dock=$(dock_file)
  if [[ -n $dock ]]; then
    {
      sed -n '/^#/p' "$dock"
      dock_now
    } > "$work/dock.txt"
    cmp -s "$work/dock.txt" "$dock" || cp "$work/dock.txt" "$dock"
  fi
fi

# --- files -------------------------------------------------------------------------------------

if wants files; then
  echo "Recording files"
  while IFS=$'\t' read -r layer rel; do
    if denied "$rel"; then
      note "Not copied, it may hold a secret: \`~/$rel\` (remove it from ${layer#"$REPO"/}/files)"
    elif [[ ! -f $HOME/$rel ]]; then
      note "Tracked but not on this machine: \`~/$rel\`"
    elif ! cmp -s "$HOME/$rel" "$layer/files/$rel"; then
      cp "$HOME/$rel" "$layer/files/$rel"
    fi
  done < <(files_list)
fi

# --- pull request ------------------------------------------------------------------------------

if ((!pr)); then
  echo "Done: files written, nothing committed."
  if [[ -s $notes ]]; then echo; cat "$notes"; fi
  exit 0
fi

git add --all
if git diff --cached --quiet; then
  echo "Nothing changed since the last capture."
  if [[ -n $new_branch ]]; then git switch --quiet main; git branch --quiet --delete "$new_branch"; fi
  exit 0
fi
gitleaks git --pre-commit --staged --redact --no-banner ||
  die "gitleaks found what looks like a secret, so nothing was committed. Remove it, then run this again."

stat=$(git diff --cached --stat=100 | sed 's/^ *//')
git commit --quiet -m "Capture $MACHINE, $today" -m "$stat"
git push --quiet --set-upstream origin HEAD
# Describe the whole pull request, which may hold earlier captures too.
stat=$(git diff --stat=100 origin/main...HEAD | sed 's/^ *//')

{
  echo "Captured from **$MACHINE** by \`kitroll capture\` on $today."
  echo
  echo '```'
  echo "$stat"
  echo '```'
  if [[ -s $notes ]]; then
    echo
    echo "### Worth a look"
    echo
    cat "$notes"
  fi
  echo
  echo "A change under \`shared/\` or \`macos/\` reaches every Mac once merged. To keep it to this"
  echo "machine instead, move it into \`machines/$MACHINE/\` on this branch."
} > "$work/body.md"

url=$(gh pr view --json url,state --jq 'select(.state == "OPEN") | .url' 2>/dev/null || true)
if [[ -n $url ]]; then
  gh pr edit --body-file "$work/body.md" >/dev/null
  echo "Updated $url"
else
  gh pr create --base main --title "Capture $MACHINE, $today" --body-file "$work/body.md"
fi
