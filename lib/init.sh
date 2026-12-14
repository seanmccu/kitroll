#!/usr/bin/env bash
# Makes a folder a settings repo.
set -euo pipefail
# shellcheck source=lib/common.sh
source "$(dirname "$0")/common.sh"

usage() {
  cat <<'EOF'
Usage: kitroll init DIR

Makes DIR a settings repo: the folder layout, a .gitignore, and a git repository if DIR isn't in
one. A file that's already there is left alone, so it's safe to run again.
EOF
}

case ${1:-} in
  -h|--help) usage; exit 0 ;;
  ''|-*) usage >&2; exit 2 ;;
esac
(($# == 1)) || { usage >&2; exit 2; }

mkdir -p "$1"
dir=$(cd "$1" && pwd)
template=$KITROLL/template
while IFS= read -r rel; do
  case $rel in
    gitignore|gitattributes) dest=$dir/.$rel ;;
    *) dest=$dir/$rel ;;
  esac
  [[ -e $dest ]] && continue
  mkdir -p "$(dirname "$dest")"
  cp "$template/$rel" "$dest"
  echo "  ${dest#"$dir"/}"
done < <(cd "$template" && find . -type f ! -name .DS_Store | sed 's|^\./||' | sort)

if ! git -C "$dir" rev-parse --git-dir >/dev/null 2>&1; then
  git -C "$dir" init --quiet --initial-branch=main
  echo "  (a new git repository)"
fi

cat <<EOF

$dir is a settings repo. Next:
  1. Push it to a private repository: cd "$dir" && gh repo create --private --source . --push
     after a first commit. Never a public one: it lists everything on your machines.
  2. kitroll capture   records this machine and opens a pull request.
  3. kitroll track     adds the files and settings you care about. See kitroll track --help.
EOF
