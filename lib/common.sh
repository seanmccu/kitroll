# Shared by the macOS commands. Written for the bash 3.2 that ships with macOS.
# shellcheck disable=SC2034 # KITROLL, MACHINE and the rest are used by the commands that source this.

KITROLL=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
export LC_ALL=C

die() { printf 'kitroll: %s\n' "$*" >&2; exit 1; }

# use_repo: sets REPO to the settings repo: $KITROLL_REPO, or the folder holding kitroll.conf
# at or above the current one.
use_repo() {
  local dir
  if [[ -n ${KITROLL_REPO:-} ]]; then
    [[ -f $KITROLL_REPO/kitroll.conf ]] || die "$KITROLL_REPO has no kitroll.conf: is it a settings repo? (kitroll init makes one)"
    REPO=$(cd "$KITROLL_REPO" && pwd)
    return
  fi
  dir=$PWD
  while [[ $dir != / ]]; do
    if [[ -f $dir/kitroll.conf ]]; then REPO=$dir; return; fi
    dir=$(dirname "$dir")
  done
  die "run this inside your settings repo, or pass --repo DIR (kitroll init makes one)"
}

# Paths under the home folder that hold secrets. Nothing matching these is ever copied into the repo.
DENY_PATTERNS=(
  '.ssh/*' '.gnupg/*' '.aws/*' '.azure/*' '.kube/*' '.docker/config.json'
  '.netrc' '.npmrc' '.pypirc' '.git-credentials' '.config/gh/hosts.yml'
  '.config/1Password/*' '.claude.json*' '.parsec/user.bin'
  '*.pem' '*.key' '*.p12' '*.pfx' '*id_rsa*' '*id_ed25519*' '*id_ecdsa*'
  '*.env' '*.env.*' '*secret*' '*token*' '*credential*' '*password*'
)

# denied REL: succeeds if REL (a path relative to home) may hold a secret.
denied() {
  local pattern
  for pattern in "${DENY_PATTERNS[@]}"; do
    # shellcheck disable=SC2053 # the pattern is a glob on purpose
    [[ $1 == $pattern ]] && return 0
  done
  return 1
}

# use_machine [NAME]: sets MACHINE and MACHINE_DIR. Remembers the name in .machine and asks for it
# the first time.
use_machine() {
  local name=${1:-} suggest
  if [[ -z $name && -f $REPO/.machine ]]; then name=$(<"$REPO/.machine"); fi
  if [[ -z $name ]]; then
    suggest=$(scutil --get ComputerName | sed -e "s/'//g" -e $'s/\xe2\x80\x99//g' |
      tr '[:upper:]' '[:lower:]' | tr -cs 'a-z0-9' '-' | sed -e 's/^-*//' -e 's/-*$//')
    [[ -t 0 ]] || die "which machine is this? Pass --machine NAME, for example --machine $suggest"
    read -r -p "Folder name for this machine in machines/ [$suggest]: " name
    name=${name:-$suggest}
  fi
  [[ $name =~ ^[a-z0-9][a-z0-9-]*$ ]] || die "a machine name is lowercase letters, digits and dashes: $name"
  printf '%s\n' "$name" > "$REPO/.machine"
  MACHINE=$name
  MACHINE_DIR=$REPO/machines/$name
  if [[ -f $MACHINE_DIR/machine.conf ]]; then
    grep -q '^os = macos$' "$MACHINE_DIR/machine.conf" || die "machines/$name is not a Mac (see its machine.conf)"
  fi
}

# Layers from least to most specific. A later layer wins.
layers() { printf '%s\n' "$REPO/shared" "$REPO/macos" "$MACHINE_DIR"; }

# A settings domain is a `defaults` domain such as com.apple.dock, or "currentHost DOMAIN" for one
# that `defaults -currentHost` keeps for this Mac alone (in ~/Library/Preferences/ByHost).

# dflt DOMAIN VERB [ARGS...]: runs `defaults VERB` on a settings domain.
dflt() {
  local domain=$1 verb=$2
  shift 2
  if [[ $domain == 'currentHost '* ]]; then
    defaults -currentHost "$verb" "${domain#currentHost }" "$@"
  else
    defaults "$verb" "$domain" "$@"
  fi
}

plist() { /usr/bin/python3 -I "$KITROLL/lib/plist.py" "$@"; }

# blocked DOMAIN: succeeds if the domain belongs to a protected app, such as Safari, whose settings
# macOS won't let kitroll read without Full Disk Access.
blocked() {
  local app=${1#currentHost } err
  [[ -d $HOME/Library/Containers/$app ]] || return 1
  err=$(ls "$HOME/Library/Containers/$app/Data/Library/Preferences" 2>&1 >/dev/null) && return 1
  [[ $err == *'Operation not permitted'* ]]
}

# host_app: the name of the app kitroll runs in, which is the one that needs Full Disk Access.
host_app() {
  local path=''
  if [[ -n ${__CFBundleIdentifier:-} ]]; then
    path=$(mdfind "kMDItemCFBundleIdentifier == '$__CFBundleIdentifier'" 2>/dev/null | head -n 1)
  fi
  if [[ -n $path ]]; then basename "$path" .app; else echo 'the app you run kitroll in'; fi
}

# full_disk_access: how to let kitroll read protected apps' settings.
full_disk_access() { echo "give $(host_app) Full Disk Access in System Settings > Privacy & Security > Full Disk Access"; }

# plist_file LAYER DOMAIN KEY: where a list or dictionary setting's value is kept.
plist_file() {
  local domain=$2 key=${3//\//%2F}
  if [[ $domain == 'currentHost '* ]]; then domain=currentHost/${domain#currentHost }; fi
  printf '%s/settings/%s/%s.plist\n' "$1" "$domain" "$key"
}

# settings_list FILE: prints domain<TAB>key<TAB>type<TAB>layer<TAB>value for each setting in FILE.
# The value is last because it can be empty, and read skips an empty field in the middle.
settings_list() {
  local file=$1 domain='' line key rest layer
  [[ -f $file ]] || return 0
  layer=$(dirname "$file")
  while IFS= read -r line || [[ -n $line ]]; do
    line=${line%$'\r'}
    [[ $line =~ ^[[:space:]]*(#|$) ]] && continue
    if [[ $line =~ ^\[(.+)\]$ ]]; then domain=${BASH_REMATCH[1]}; continue; fi
    [[ $line == *' = '* ]] || die "${file#"$REPO"/}: expected 'key = type value': $line"
    [[ -n $domain ]] || die "${file#"$REPO"/}: a setting before any [domain]: $line"
    key=${line%% = *}
    key=${key#"${key%%[![:space:]]*}"}
    rest=${line#* = }
    if [[ $rest == *' '* ]]; then
      printf '%s\t%s\t%s\t%s\t%s\n' "$domain" "$key" "${rest%% *}" "$layer" "${rest#* }"
    else
      printf '%s\t%s\t%s\t%s\t\n' "$domain" "$key" "$rest" "$layer"
    fi
  done < "$file"
}

# setting_now DOMAIN KEY: prints type<TAB>value as this Mac has it, or nothing if it isn't set.
# Lists, dictionaries, data and dates are type plist, with no value: setting_plist gets those.
setting_now() {
  local type value
  type=$(dflt "$1" read-type "$2" 2>/dev/null) || return 0
  case ${type#Type is } in
    boolean) type=bool; value=$(dflt "$1" read "$2"); if [[ $value == 1 ]]; then value=true; else value=false; fi ;;
    integer) type=int; value=$(dflt "$1" read "$2") ;;
    float) type=float; value=$(dflt "$1" read "$2") ;;
    string) type=string; value=$(dflt "$1" read "$2") ;;
    *) type=plist; value='' ;;
  esac
  printf '%s\t%s\n' "$type" "$value"
}

# setting_plist DOMAIN KEY: prints the setting's value as an XML plist.
setting_plist() { dflt "$1" export - | plist extract "$2"; }

# setting_write DOMAIN KEY TYPE VALUE [PLIST_FILE]
setting_write() {
  case $3 in
    bool|int|float|string) dflt "$1" write "$2" "-$3" "$4" ;;
    plist) dflt "$1" write "$2" "$(plist fragment "$5")" ;;
    *) die "[$1] $2: type $3 is not one of bool, int, float, string, plist" ;;
  esac
}

# dock_file: the dock.txt of the most specific layer that has one, or nothing if the Dock isn't tracked.
dock_file() {
  local layer
  while IFS= read -r layer; do
    if [[ -f $layer/dock.txt ]]; then printf '%s\n' "$layer/dock.txt"; return; fi
  done < <(layers | tail -r)
}

# dock_now: the apps in the Dock, one path a line.
dock_now() { defaults export com.apple.dock - | plist dock-list; }

# safari_extensions: prints id<TAB>app for each Safari extension installed.
safari_extensions() {
  local kind
  for kind in web-extension content-blocker extension; do
    pluginkit -m -v -p "com.apple.Safari.$kind" 2>/dev/null
  done | awk -F'\t' 'NF >= 4 {
      id = $1; sub(/^[[:space:]]+/, "", id); sub(/\(.*$/, "", id)
      app = $NF; sub(/\.app\/Contents\/.*$/, "", app); sub(/^.*\//, "", app)
      print id "\t" app
    }' | sort -u
}

# files_list: prints layer<TAB>rel for each tracked file, only from the most specific layer that has it.
files_list() {
  local layer rel seen=$'\n'
  while IFS= read -r layer; do
    [[ -d $layer/files ]] || continue
    while IFS= read -r rel; do
      printf '%s\t%s\n' "$layer" "$rel"
    done < <(cd "$layer/files" && find . -type f ! -name .gitkeep ! -name .DS_Store | sed 's|^\./||' | sort)
  done < <(layers | tail -r) | while IFS=$'\t' read -r layer rel; do
    case $seen in *$'\n'"$rel"$'\n'*) continue ;; esac
    seen=$seen$rel$'\n'
    printf '%s\t%s\n' "$layer" "$rel"
  done
}

# hand_installed_apps: the apps in /Applications that neither Homebrew nor the App Store installed,
# and that aren't Apple's, one name a line, without .app.
hand_installed_apps() {
  local casks app name id
  casks=$(brew info --cask --installed --json=v2 | jq -r '.casks[].artifacts[] | .app? // empty | .[] | strings')
  for app in /Applications/*.app; do
    [[ -d $app ]] || continue
    name=$(basename "$app")
    [[ -d $app/Contents/_MASReceipt ]] && continue
    grep -qxF -- "$name" <<< "$casks" && continue
    id=$(defaults read "$app/Contents/Info" CFBundleIdentifier 2>/dev/null || true)
    [[ $id == com.apple.* ]] && continue
    printf '%s\n' "${name%.app}"
  done
}

# brewfile_entries FILE: prints the install lines of a Brewfile, without comments.
brewfile_entries() {
  [[ -f $1 ]] || return 0
  sed -e 's/[[:space:]]*#.*$//' "$1" | grep -E '^(tap|brew|cask|mas|vscode|go|cargo|uv|whalebrew|flatpak) ' || true
}
