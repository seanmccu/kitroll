#!/usr/bin/env bash
# Starts tracking a file or a setting, so capture keeps it up to date and apply sets it.
set -euo pipefail
# shellcheck source=lib/common.sh
source "$(dirname "$0")/common.sh"

usage() {
  cat <<'EOF'
Usage: kitroll track file PATH [--to shared|macos|machine] [--machine NAME]
       kitroll track setting DOMAIN KEY [--to macos|machine] [--machine NAME]

Adds a file in your home folder, or a `defaults` setting, to your settings repo with its value on this Mac.
  --to machine   only this machine (the default): machines/NAME
  --to macos     every Mac: macos/
  --to shared    every machine, Mac or Windows (files only): shared/

Find a setting's domain and key with kitroll watch-settings.
EOF
}

what=${1:-}
[[ $what == file || $what == setting ]] || { usage >&2; exit 2; }
shift
args=() to=machine machine=''
while (($#)); do
  case $1 in
    --to) to=${2:?--to needs shared, macos or machine}; shift ;;
    --machine) machine=${2:?--machine needs a name}; shift ;;
    -h|--help) usage; exit 0 ;;
    *) args+=("$1") ;;
  esac
  shift
done

use_repo
use_machine "$machine"
case $to in
  machine) layer=$MACHINE_DIR ;;
  macos) layer=$REPO/macos ;;
  shared) [[ $what == file ]] || die "settings differ between Mac and Windows: use --to macos or --to machine"
          layer=$REPO/shared ;;
  *) die "--to takes shared, macos or machine, not $to" ;;
esac
mkdir -p "$layer"
if [[ $layer == "$MACHINE_DIR" && ! -f $MACHINE_DIR/machine.conf ]]; then
  printf 'os = macos\n' > "$MACHINE_DIR/machine.conf"
fi

if [[ $what == file ]]; then
  ((${#args[@]} == 1)) || { usage >&2; exit 2; }
  path=${args[0]}
  case $path in
    "~/"*) path=$HOME/${path#"~/"} ;;
    /*) ;;
    *) path=$PWD/$path ;;
  esac
  [[ -f $path ]] || die "not a file: $path"
  path=$(cd "$(dirname "$path")" && pwd -P)/$(basename "$path")
  home=$(cd "$HOME" && pwd -P)
  [[ $path == "$home"/* ]] || die "only files in your home folder can be tracked: $path"
  rel=${path#"$home"/}
  denied "$rel" && die "~/$rel may hold a secret, so kitroll won't track it"
  for l in "$REPO/shared" "$REPO/macos" "$MACHINE_DIR"; do
    [[ -f $l/files/$rel ]] && die "~/$rel is already tracked in ${l#"$REPO"/}/files"
  done
  mkdir -p "$(dirname "$layer/files/$rel")"
  cp "$path" "$layer/files/$rel"
  echo "Tracking ~/$rel in ${layer#"$REPO"/}/files"
  exit 0
fi

((${#args[@]} == 2)) || { usage >&2; exit 2; }
domain=${args[0]} key=${args[1]}
now=$(setting_now "$domain" "$key")
[[ -n $now ]] || die "[$domain] $key is not set on this Mac"
type=${now%%$'\t'*} value=${now#*$'\t'}
[[ $type != unsupported ]] || die "[$domain] $key is not a bool, int, float or string, so kitroll can't track it"
file=$layer/settings.conf
if grep -qxF -- "$domain"$'\t'"$key" < <(settings_list "$file" | cut -f1,2); then
  die "[$domain] $key is already in ${file#"$REPO"/}"
fi
touch "$file"
SECTION="[$domain]" LINE="$key = $type${value:+ $value}" awk '
  { line[NR] = $0 }
  $0 == ENVIRON["SECTION"] { inside = 1; at = NR; next }
  inside && /^\[/ { inside = 0 }
  inside && $0 !~ /^[[:space:]]*$/ { at = NR }
  END {
    for (i = 1; i <= NR; i++) { print line[i]; if (i == at) print ENVIRON["LINE"] }
    if (!at) { if (NR) print ""; print ENVIRON["SECTION"]; print ENVIRON["LINE"] }
  }' "$file" > "$file.new"
mv "$file.new" "$file"
echo "Tracking [$domain] $key = $type $value in ${file#"$REPO"/}"
