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
  '.config/1Password/*' '.claude.json*'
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

# settings_list FILE: prints domain<TAB>key<TAB>type<TAB>value for each setting in FILE.
settings_list() {
  local file=$1 domain='' line key rest
  [[ -f $file ]] || return 0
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
      printf '%s\t%s\t%s\t%s\n' "$domain" "$key" "${rest%% *}" "${rest#* }"
    else
      printf '%s\t%s\t%s\t\n' "$domain" "$key" "$rest"
    fi
  done < "$file"
}

# setting_now DOMAIN KEY: prints type<TAB>value as this Mac has it, or nothing if it isn't set.
# The type is unsupported for arrays, dictionaries, data and dates.
setting_now() {
  local type value
  type=$(defaults read-type "$1" "$2" 2>/dev/null) || return 0
  value=$(defaults read "$1" "$2")
  case ${type#Type is } in
    boolean) type=bool; if [[ $value == 1 ]]; then value=true; else value=false; fi ;;
    integer) type=int ;;
    float) type=float ;;
    string) type=string ;;
    *) type=unsupported; value='' ;;
  esac
  printf '%s\t%s\n' "$type" "$value"
}

# setting_write DOMAIN KEY TYPE VALUE
setting_write() {
  case $3 in
    bool|int|float|string) defaults write "$1" "$2" "-$3" "$4" ;;
    *) die "[$1] $2: type $3 is not one of bool, int, float, string" ;;
  esac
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

# brewfile_entries FILE: prints the install lines of a Brewfile, without comments.
brewfile_entries() {
  [[ -f $1 ]] || return 0
  sed -e 's/[[:space:]]*#.*$//' "$1" | grep -E '^(tap|brew|cask|mas|vscode|go|cargo|uv|whalebrew|flatpak) ' || true
}
