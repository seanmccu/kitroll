#!/bin/bash
# Sets up a new Mac with one command: installs what kitroll needs, and restores this Mac from your settings repo.
#
#   /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/seanmccu/kitroll/main/setup.sh)" \
#     setup https://github.com/you/my-macs.git --name desktop
#
# It is safe to run again: what is there already stays as it is, so it goes on where it stopped. It stores no password,
# and answers none of kitroll's questions. docs/new-mac.md says what each step does.
#
# A new Mac has only macOS's own bash, which is 3.2. main is called in the last line, so a download that was cut off
# runs nothing.
set -euo pipefail

# The kitroll that it installs: the newest release. With an exact version, uv tool upgrade wouldn't update it later, and
# without any, uv takes the empty 0.0.0 that held the name if it can't use a newer one. The tests put their own here
KITROLL="kitroll>=0.1.0"
PYTHON=3.14 # as in .python-version
OLDEST_MACOS=26 # what CI's Macs have, so the live test runs on it
HOMEBREW=/opt/homebrew # where it is with Apple silicon
HOMEBREWS_PATH=/etc/paths.d/homebrew # what puts it on the PATH of new windows. Its installer writes that at its end
# Every user may read this file, but macOS lets only an app with Full Disk Access do it
PROTECTED=/Library/Preferences/com.apple.TimeMachine.plist
HOMEBREW_INSTALLER=https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh
TOOLS=(gh gitleaks mas uv)

USAGE="usage: setup [<repo-url> [--name NAME]]

Installs Homebrew, gh, gitleaks, mas, uv and kitroll, and signs in to GitHub if your settings repo is there. Then it
runs kitroll restore with the URL of that repo, and the name of the Mac in there that this one is. If this Mac is set
up already, it runs kitroll apply. Without a URL it stops after the install."

url="" name=""

# In the forms of kitroll's own output (docs/cli.md)
heading() { echo "==> $*"; }
item() { echo "    $*"; }
ok() { item "ok $*"; }
warn() { item "!! $*"; }
stop() {
  echo "setup: error: $*" >&2
  exit 1
}

# How long a step took. bash counts SECONDS up by itself, and each step starts it again
took() { ok "$1: $SECONDS s"; }

over_ssh() { [ -n "${SSH_CONNECTION-}" ]; }

# Whether the window that this runs in finds a program by itself. It keeps the PATH that it had
window_finds() { PATH=$WINDOW_PATH /bin/bash -c "command -v $1" >/dev/null; }

arguments() {
  while [ $# -gt 0 ]; do
    case $1 in
      -h | --help)
        echo "$USAGE"
        exit 0
        ;;
      --name)
        [ -n "${2-}" ] || wrong_usage "--name needs the name of a Mac"
        name=$2
        shift
        ;;
      --name=?*) name=${1#--name=} ;;
      -*) wrong_usage "there is no option $1" ;;
      *)
        [ -z "$url" ] || wrong_usage "there can be only one repo"
        url=$1
        ;;
    esac
    shift
  done
  [ -z "$name" ] || [ -n "$url" ] || wrong_usage "--name needs the URL of your settings repo before it"
}

wrong_usage() {
  printf '%s\n\nsetup: error: %s\n' "$USAGE" "$1" >&2
  exit 2
}

# A newer macOS than kitroll knows is fine: what it can't do there, it says itself
supported_mac() {
  local system macos
  system=$(uname -sm)
  [ "$system" = "Darwin arm64" ] || stop "kitroll needs a Mac with Apple silicon, and this is $system"
  macos=$(sw_vers -productVersion)
  [ "${macos%%.*}" -ge "$OLDEST_MACOS" ] ||
    stop "kitroll needs macOS $OLDEST_MACOS or newer, and this Mac has $macos. Update it in System Settings > General" \
      "> Software Update, and run the same command again"
}

# macOS never asks for this one, and gives it only to an app that was started after somebody turned it on. So it comes
# first, before there is anything to start over
full_disk_access() {
  [ -e "$PROTECTED" ] || return 0 # nothing to tell it by. kitroll says what it can't read or set
  heading "Full Disk Access"
  if [ -r "$PROTECTED" ]; then
    ok "it is on"
    return
  fi
  warn "it is off. What macOS protects waits without it, such as the accessibility settings"
  if over_ssh; then
    warn "this can't be done over SSH. On the Mac's screen, open System Settings > General > Sharing, click the (i)" \
      "next to Remote Login, and turn on Allow full disk access for remote users. Then connect again"
  else
    open "x-apple.systempreferences:com.apple.settings.PrivacySecurity.extension?Privacy_AllFiles" || true
    warn "in System Settings > Privacy & Security > Full Disk Access, turn it on for the app that this runs in, such as" \
      "Terminal. Then quit that app and open it again"
  fi
  local answer=""
  read -r -p "Go on without it? [y/N] " answer || true
  case $answer in
    [yY] | [yY][eE][sS]) ;;
    *) stop "stopped. Once it is on, run the same command again" ;;
  esac
}

homebrew() {
  heading "Homebrew, with Apple's command line tools and git"
  SECONDS=0
  # One that was cut off can have brew and not be on the PATH. The installer goes on with that
  if [ -x "$HOMEBREW/bin/brew" ] && { [ -e "$HOMEBREWS_PATH" ] || window_finds brew; }; then
    ok "it is there"
    return
  fi
  local installer keeper
  installer=$(curl -fsSL "$HOMEBREW_INSTALLER") || stop "Homebrew's installer couldn't be downloaded"
  item "it needs the password of an administrator, which isn't stored"
  # Not sudo -v, which can ask for a password where nothing else needs one
  sudo true || stop "Homebrew can't be installed without the password of an administrator"
  # sudo forgets it after a few minutes, and Apple's tools can take longer. It ends with this script, also after Ctrl+C
  while kill -0 $$ && sudo -n true; do sleep 60; done >/dev/null 2>&1 &
  keeper=$!
  # If Apple's tools can't be installed without a window, the installer opens one and waits. Over SSH nobody sees that,
  # so there it gets no input, and stops
  if over_ssh; then
    NONINTERACTIVE=1 /bin/bash -c "$installer" </dev/null || true
  else
    NONINTERACTIVE=1 /bin/bash -c "$installer" || true
  fi
  kill "$keeper" 2>/dev/null || true
  wait "$keeper" 2>/dev/null || true # or bash says that it was terminated
  sudo -k # nothing after this may use it without asking
  if [ ! -x "$HOMEBREW/bin/brew" ]; then
    ! over_ssh || warn "Apple's command line tools can need a window: run xcode-select --install on the Mac's screen"
    stop "Homebrew wasn't installed, and its own lines above say why. Run the same command again to go on"
  fi
  took "installed"
}

tools() {
  heading "What kitroll needs"
  SECONDS=0
  local tool missing=()
  for tool in "${TOOLS[@]}"; do
    if command -v "$tool" >/dev/null; then ok "$tool is there"; else missing+=("$tool"); fi
  done
  [ ${#missing[@]} -gt 0 ] || return 0
  brew install --quiet "${missing[@]}" || stop "Homebrew couldn't install all of it. Run the same command again to go on"
  took "installed ${missing[*]}"
}

# Only for HTTPS: with an SSH URL, git signs in with a key, which gh has no part in
on_github() { [[ "$url" =~ ^https://([^/@]*@)?github\.com/ ]]; }

github() {
  on_github || return 0
  heading "GitHub"
  SECONDS=0
  if gh auth status --hostname github.com >/dev/null 2>&1; then
    ok "signed in"
  else
    item "open the address below in a browser on any device, and enter the code"
    gh auth login --hostname github.com --git-protocol https --web ||
      stop "not signed in to GitHub. Run the same command again to go on"
    took "signed in"
  fi
  let_git_in
}

# git gets its sign-in from gh, if it has none that works
let_git_in() {
  ! GIT_TERMINAL_PROMPT=0 git ls-remote "$url" >/dev/null 2>&1 || return 0
  if gh auth setup-git --hostname github.com; then
    ok "git signs in to GitHub with gh from now on, which is in .gitconfig"
  else
    warn "git isn't signed in to GitHub: gh auth setup-git does that"
  fi
}

install_kitroll() {
  heading "kitroll"
  SECONDS=0
  # Does nothing if one is there already
  uv tool install --quiet --python "$PYTHON" "$KITROLL" || stop "kitroll couldn't be installed"
  took "$(kitroll --version)"
}

set_up() {
  local home=${KITROLL_HOME:-$HOME/.kitroll} command code=0
  SECONDS=0
  # A Mac that has this folder is set up (docs/design.md)
  if [ -d "$home/repo" ]; then
    command="kitroll apply"
    heading "$command, since this Mac is set up already. kitroll config shows as which one"
    kitroll apply || code=$?
  elif [ -n "$url" ]; then
    command="kitroll restore"
    heading "$command"
    kitroll restore "$url" ${name:+--name "$name"} || code=$?
  else
    heading "Installed. Set this Mac up with one of these"
    item "kitroll add <repo-url>: adds it to your settings repo as a new one, such as your first Mac"
    item "kitroll restore <repo-url> --name <name>: makes it one that the repo has"
    item "git has to be signed in to where that repo is. For GitHub: gh auth login --git-protocol https --web"
    return
  fi
  [ "$code" != 130 ] || exit 130 # Ctrl+C
  [ -d "$home/repo" ] || stop "this Mac isn't set up yet, and kitroll says above why. Run the same command again to go on"
  heading "This Mac is set up"
  item "$command took $SECONDS s, with your answers"
  # On a new Mac that is normal, such as for an app that its installer has just started
  [ "$code" = 0 ] || warn "something still waits, and kitroll says above what and why. kitroll apply goes on with it"
}

# What an apply brought can change these two: .gitconfig, and what sets the PATH
check_the_rest() {
  ! on_github || let_git_in
  local shell=${SHELL:-/bin/zsh} add_it=""
  # With the PATH that a new window starts from, and not the one from above
  if ! PATH=/usr/bin:/bin:/usr/sbin:/sbin "$shell" -lic 'command -v kitroll' </dev/null >/dev/null 2>&1; then
    add_it="$(command -v uv) tool update-shell && " # by its path, since this window may not find uv either
  elif window_finds kitroll; then
    return
  fi
  heading "kitroll isn't on your PATH yet. To go on in this window, run this first"
  item "${add_it}exec $shell -l"
}

main() {
  arguments "$@"
  [ -t 0 ] && [ -t 2 ] || stop "it has questions for you, so run it in a terminal"
  supported_mac
  WINDOW_PATH=$PATH # what the window goes on with once this script is done
  export PATH="$HOMEBREW/bin:$HOMEBREW/sbin:$HOME/.local/bin:$PATH"
  caffeinate -i -w $$ & # or the Mac goes to sleep while nobody is there
  full_disk_access
  homebrew
  tools
  github
  install_kitroll
  set_up
  check_the_rest
}

main "$@"
