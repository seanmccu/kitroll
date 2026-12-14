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
             (less what macos/Brewfile already lists), and apps installed by hand in
             machines/NAME/other-apps.txt
  settings   the current value of each setting in macos/settings.conf and
             machines/NAME/settings.conf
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
  brew bundle dump --file="$work/Brewfile" --force --describe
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
fi

# --- settings ----------------------------------------------------------------------------------

if wants settings; then
  echo "Recording settings"
  : > "$work/claimed"
  # Most specific first, so a machine's own line wins over the one in macos/.
  for file in "$MACHINE_DIR/settings.conf" "$REPO/macos/settings.conf"; do
    [[ -f $file ]] || continue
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
      now=$(setting_now "$domain" "$key")
      if [[ -z $now ]]; then
        note "Not set here, left as it was: [$domain] $key"
        printf '%s\n' "$line"
      elif [[ ${now%%$'\t'*} == unsupported ]]; then
        note "Not a bool, int, float or string here, left as it was: [$domain] $key"
        printf '%s\n' "$line"
      else
        value=${now#*$'\t'}
        printf '%s%s = %s%s\n' "$indent" "$key" "${now%%$'\t'*}" "${value:+ $value}"
      fi
    done < "$file" > "$work/settings.conf"
    cmp -s "$work/settings.conf" "$file" || cp "$work/settings.conf" "$file"
  done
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
