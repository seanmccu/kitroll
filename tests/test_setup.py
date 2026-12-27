"""setup.sh, the one command for a new Mac, run on a made-up Mac: a folder has stand-ins for all programs that it may
find, and Homebrew's folder is in tmp_path. The live test runs it for real."""

import re
import shutil
import subprocess
from pathlib import Path

import pytest
from machines import ROOT, at_a_terminal

SCRIPT = ROOT / "setup.sh"
URL = "https://github.com/you/my-macs.git"
OWN_REPO = "https://github.com/seanmccu/kitroll"
PANE = "open x-apple.systempreferences:com.apple.settings.PrivacySecurity.extension?Privacy_AllFiles"
PINNED = re.search(r'^KITROLL="(.*)"$', SCRIPT.read_text(encoding="utf-8"), re.MULTILINE)
assert PINNED

# What each program does here, after it wrote its name and arguments to $CALLS. The first ones come with a Mac, and the
# others are there once something installed them
MACS_OWN = {
    "caffeinate": "",
    "curl": '/bin/cat "$MAC/installer"',
    "git": '[ -e "$MAC/git-signs-in" ]',
    "open": "",
    "sleep": "exec /bin/sleep 0.1",
    "sudo": "",
    "sw_vers": 'echo "${MACOS:-26.6.2}"',
    "uname": 'echo "${SYSTEM:-Darwin arm64}"',
    "a-shell": '[ -e "$MAC/on-the-path" ] && [ "$PATH" = /usr/bin:/bin:/usr/sbin:/sbin ]',
}
LATER = {
    "brew": 'shift 2; for name; do [ ! -e "$LATER/$name" ] || /bin/cp "$LATER/$name" "$BREW"; done',
    "gh": """case $2 in
status) [ -e "$MAC/signed-in" ] ;;
login) : > "$MAC/signed-in" ;;
setup-git) : > "$MAC/git-signs-in" ;;
esac""",
    "gitleaks": "",
    "mas": "",
    "uv": '/bin/mkdir -p "$HOME/.local/bin" && /bin/cp "$LATER/kitroll" "$HOME/.local/bin"',
    "kitroll": """case $1 in
--version) echo "kitroll 1.2.3"; exit ;;
restore-mac) /bin/mkdir -p "$HOME/.kitroll/repo" ;;
esac
[ ! -e "$MAC/other-gitconfig" ] || /bin/rm -f "$MAC/git-signs-in"
exit "${ENDS_WITH:-0}\"""",
}
# Homebrew's installer, which the script gets with curl
INSTALLER = """echo "installer NONINTERACTIVE=$NONINTERACTIVE $([ -t 0 ] && echo with input)" >> "$CALLS"
if [ -e "$MAC/cut-off" ]; then
  while [[ "$(<"$CALLS")" != *"sudo -n true"* ]]; do /bin/sleep 0.1; done
  kill -9 $PPID
fi
[ ! -e "$MAC/broken-installer" ] && /bin/mkdir -p "$BREW" && /bin/cp "$LATER/brew" "$BREW" &&
  [ ! -e "$MAC/cut-off-at-its-end" ] && : > "$MAC/homebrews-path"
"""
# What the script starts again and again, or in the background, and what only looks at the Mac
UNCOUNTED = ("sudo -n", "sleep", "caffeinate", "sw_vers", "uname")


class NewMac:
    def __init__(self, folder: Path) -> None:
        self.folder, self.home, self.homebrew = folder, folder / "home", folder / "homebrew"
        self.calls = folder / "calls"
        self.env = {
            "HOME": str(self.home),
            "PATH": str(folder / "macs-own"),
            "SHELL": str(folder / "macs-own/a-shell"),
            "MAC": str(folder),
            "CALLS": str(self.calls),
            "LATER": str(folder / "later"),
            "BREW": str(self.homebrew / "bin"),
        }
        self.home.mkdir()
        for place, programs in (("macs-own", MACS_OWN), ("later", LATER)):
            (folder / place).mkdir()
            for name, does in programs.items():
                self.program(place, name, does)
        (folder / "installer").write_text(INSTALLER, encoding="utf-8")
        self.protected = folder / "protected"
        self.protected.touch(mode=0)
        self.has("on-the-path")

    def program(self, place: str, name: str, does: str) -> None:
        path = self.folder / place / name
        path.write_text(f'#!/bin/bash\necho "${{0##*/}} $*" >> "$CALLS"\n{does}\n', encoding="utf-8")
        path.chmod(0o755)

    def has(self, what: str) -> None:
        (self.folder / what).touch()

    def with_full_disk_access(self) -> None:
        self.protected.chmod(0o644)

    def script(self, kitroll: str | None = None) -> str:
        """The script with this Mac's Homebrew and protected file, and another kitroll to install."""
        text = SCRIPT.read_text(encoding="utf-8")
        assert PINNED
        paths = self.folder / "homebrews-path"
        for name, here in (("HOMEBREW", self.homebrew), ("HOMEBREWS_PATH", paths), ("PROTECTED", self.protected)):
            text, times = re.subn(rf"^{name}=/\S*", f"{name}={here}", text, flags=re.MULTILINE)
            assert times == 1, name
        return text.replace(PINNED[0], f'KITROLL="{kitroll}"') if kitroll else text

    def run(
        self, *arguments: str, typed: str = "", kitroll: str | None = None, **env: str
    ) -> subprocess.CompletedProcess[str]:
        """Run it as the README says, with somebody at the terminal. What it called is in self.called()."""
        self.calls.write_text("")
        command = ["/bin/bash", "-c", self.script(kitroll), "setup", *arguments]
        return at_a_terminal(command, typed, env=self.env | env, cwd=self.home)

    def called(self) -> list[str]:
        lines = [line.strip() for line in self.calls.read_text(encoding="utf-8").splitlines()]
        return [line for line in lines if not line.startswith(UNCOUNTED)]


@pytest.fixture
def mac(tmp_path: Path) -> NewMac:
    return NewMac(tmp_path)


INSTALLS_HOMEBREW = [
    "curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh",
    "sudo true",
    "installer NONINTERACTIVE=1 with input",
    "sudo -k",
]
SIGNS_IN = [
    "gh auth status --hostname github.com",
    "gh auth login --hostname github.com --git-protocol https --web",
    f"git ls-remote {URL}",
    "gh auth setup-git --hostname github.com",
]
INSTALLS_KITROLL = [f"uv tool install --quiet --python 3.14 {PINNED[1]}", "kitroll --version"]
CHECKS = [f"git ls-remote {URL}", "a-shell -lic command -v kitroll"]
AGAIN = ["gh auth status --hostname github.com", f"git ls-remote {URL}", *INSTALLS_KITROLL]


def test_one_command_sets_up_a_new_mac_and_a_second_run_does_nothing_twice(mac: NewMac) -> None:
    done = mac.run(URL, "--name", "desktop", typed="y\n")
    assert done.returncode == 0, done
    assert mac.called() == [
        PANE,
        *INSTALLS_HOMEBREW,
        "brew install --quiet gh gitleaks mas uv",
        *SIGNS_IN,
        *INSTALLS_KITROLL,
        f"kitroll restore-mac {URL} --name desktop",
        *CHECKS,
    ]
    assert "==> This Mac is set up\n" in done.stdout and "!! something still waits" not in done.stdout
    assert "Terminated" not in done.stderr
    assert "caffeinate -i -w " in mac.calls.read_text()
    for step in ("installed", "installed gh gitleaks mas uv", "signed in", "kitroll 1.2.3"):
        assert re.search(rf"^    ok {step}: \d+ s$", done.stdout, re.MULTILINE), step
    assert re.search(r"^    kitroll restore-mac took \d+ s", done.stdout, re.MULTILINE)

    mac.with_full_disk_access()
    again = mac.run(URL, "--name", "desktop")
    assert again.returncode == 0, again
    assert mac.called() == [*AGAIN, "kitroll apply", *CHECKS]
    assert "Go on without it?" not in again.stderr


# What fails, and what the next run doesn't do any more
STOPS = {
    "curl": ([], "Homebrew's installer couldn't be downloaded"),
    "sudo": ([], "Homebrew can't be installed without the password of an administrator"),
    "installer": ([], "Homebrew wasn't installed"),
    "brew": (INSTALLS_HOMEBREW, "Homebrew couldn't install all of it"),
    "gh": ([*INSTALLS_HOMEBREW, "brew install --quiet gh gitleaks mas uv"], "not signed in to GitHub"),
    "uv": ([*INSTALLS_HOMEBREW, SIGNS_IN[1], SIGNS_IN[3]], "kitroll couldn't be installed"),
    "kitroll": ([*INSTALLS_HOMEBREW, SIGNS_IN[1], SIGNS_IN[3]], "this Mac isn't set up yet"),
}


@pytest.mark.parametrize("what", STOPS)
def test_stopped_at_any_step_the_next_run_goes_on_from_there(mac: NewMac, what: str) -> None:
    mac.with_full_disk_access()
    already, why = STOPS[what]
    place = "macs-own" if what in MACS_OWN else "later"
    if what == "installer":
        mac.has("broken-installer")
    else:
        mac.program(place, what, "[ $1 = --version ]" if what == "kitroll" else "exit 1")
    done = mac.run(URL)
    assert done.returncode == 1
    assert f"setup: error: {why}" in done.stderr and "This Mac is set up" not in done.stdout

    (mac.folder / "broken-installer").unlink(missing_ok=True)
    if what != "installer":
        mac.program(place, what, (MACS_OWN | LATER)[what])
        for installed in (mac.homebrew / "bin" / what, mac.home / ".local/bin" / what):
            if installed.exists():
                shutil.copy(mac.folder / "later" / what, installed)
    done = mac.run(URL)
    assert done.returncode == 0, done
    called = mac.called()
    assert f"kitroll restore-mac {URL}" in called
    assert not set(already) & set(called)


def test_nothing_keeps_the_password_alive_once_the_script_is_gone(mac: NewMac) -> None:
    mac.with_full_disk_access()
    mac.has("cut-off")
    mac.calls.write_text("")
    # The window stays open, as it does after Ctrl+C. Closing it would end what is left
    window = '"$@"; /bin/sleep 0.5; echo later >> "$CALLS"; /bin/sleep 0.5'
    command = ["/bin/bash", "-c", window, "window", "/bin/bash", "-c", mac.script(), "setup", URL]
    at_a_terminal(command, "", env=mac.env, cwd=mac.home)
    before, after = mac.calls.read_text().split("later\n")
    assert "sudo -n true" in before and "sudo -n true" not in after


def test_a_homebrew_that_was_cut_off_before_it_was_on_the_path_is_finished(mac: NewMac) -> None:
    mac.with_full_disk_access()
    mac.has("cut-off-at-its-end")
    mac.run(URL)
    (mac.folder / "cut-off-at-its-end").unlink()
    assert mac.run(URL).returncode == 0 and mac.called()[: len(INSTALLS_HOMEBREW)] == INSTALLS_HOMEBREW
    assert mac.run(URL).returncode == 0 and not set(INSTALLS_HOMEBREW) & set(mac.called())


def test_a_homebrew_that_the_window_finds_is_there(mac: NewMac) -> None:
    mac.with_full_disk_access()
    shutil.copytree(mac.folder / "later", mac.homebrew / "bin")
    assert mac.run(URL, PATH=f"{mac.env['PATH']}:{mac.homebrew / 'bin'}").returncode == 0
    assert not set(INSTALLS_HOMEBREW) & set(mac.called())


def test_what_is_there_already_isnt_installed_again(mac: NewMac) -> None:
    mac.with_full_disk_access()
    mac.has("homebrews-path")
    shutil.copytree(mac.folder / "later", mac.homebrew / "bin")
    for name in ("mas", "kitroll"):
        (mac.homebrew / "bin" / name).unlink()
    mac.has("signed-in")
    mac.has("git-signs-in")
    assert mac.run(URL).returncode == 0
    assert mac.called() == ["brew install --quiet mas", *AGAIN, f"kitroll restore-mac {URL}", *CHECKS]


def test_a_mac_that_cant_show_whether_full_disk_access_is_on_isnt_asked_about_it(mac: NewMac) -> None:
    mac.protected.unlink()
    done = mac.run(URL)
    assert done.returncode == 0 and PANE not in mac.called()
    assert "Full Disk Access" not in done.stdout and "Go on without it?" not in done.stderr


def test_without_full_disk_access_it_asks_first_and_a_no_changes_nothing(mac: NewMac) -> None:
    for typed in ("n\n", "\n", ""):
        done = mac.run(URL, typed=typed)
        assert done.returncode == 1 and "run the same command again" in done.stderr
        assert mac.called() == [PANE]


def test_over_ssh_it_says_what_it_cant_do_there(mac: NewMac) -> None:
    mac.has("broken-installer")
    done = mac.run(URL, typed="y\n", SSH_CONNECTION="made up")
    assert "!! this can't be done over SSH" in done.stdout and PANE not in mac.called()
    # Without an input, Homebrew's installer doesn't wait for a window that nobody sees
    assert "installer NONINTERACTIVE=1" in mac.called()
    assert done.returncode == 1 and "run xcode-select --install on the Mac's screen" in done.stdout


def test_what_waits_after_the_apply_is_no_failure(mac: NewMac) -> None:
    mac.with_full_disk_access()
    done = mac.run(URL, ENDS_WITH="1")
    assert done.returncode == 0
    assert "==> This Mac is set up\n" in done.stdout and "!! something still waits" in done.stdout
    assert mac.run(URL, ENDS_WITH="1").returncode == 0
    assert mac.run(URL, ENDS_WITH="130").returncode == 130  # Ctrl+C


def test_without_a_url_it_only_installs_and_names_the_two_commands(mac: NewMac) -> None:
    mac.with_full_disk_access()
    done = mac.run()
    assert done.returncode == 0
    assert "kitroll add-mac <repo-url>" in done.stdout and "kitroll restore-mac <repo-url>" in done.stdout
    ran = [line for line in mac.called() if line.startswith("kitroll")]
    assert ran == ["kitroll --version"]
    assert f"git ls-remote {OWN_REPO}" in mac.called()


def test_github_is_only_for_what_comes_from_there(mac: NewMac) -> None:
    mac.with_full_disk_access()
    assert mac.run("https://git.example.com/my-macs.git", kitroll="/a/kitroll.whl").returncode == 0
    assert not [line for line in mac.called() if line.startswith(("gh", "git"))]
    assert "uv tool install --quiet --python 3.14 /a/kitroll.whl" in mac.called()


def test_git_stays_signed_in_when_the_apply_brings_another_gitconfig(mac: NewMac) -> None:
    mac.with_full_disk_access()
    mac.has("other-gitconfig")
    done = mac.run(URL)
    assert done.returncode == 0
    assert mac.called()[-3:] == [CHECKS[0], SIGNS_IN[3], CHECKS[1]]
    assert (mac.folder / "git-signs-in").exists()


@pytest.mark.parametrize("arguments", [[], [URL]])
def test_it_ends_with_what_to_run_if_its_window_doesnt_find_kitroll(mac: NewMac, arguments: list[str]) -> None:
    mac.with_full_disk_access()
    again = f"exec {mac.env['SHELL']} -l"
    done = mac.run(*arguments)
    assert done.returncode == 0 and done.stdout.endswith(f"run this first\n    {again}\n")

    (mac.folder / "on-the-path").unlink()  # new windows don't find it either
    done = mac.run(*arguments)
    uv = mac.homebrew / "bin/uv"
    assert done.returncode == 0 and done.stdout.endswith(f"run this first\n    {uv} tool update-shell && {again}\n")


def test_it_says_nothing_about_a_window_that_finds_kitroll(mac: NewMac) -> None:
    mac.with_full_disk_access()
    done = mac.run(URL, PATH=f"{mac.env['PATH']}:{mac.home / '.local/bin'}")
    assert done.returncode == 0 and "on your PATH" not in done.stdout


@pytest.mark.parametrize(
    ("arguments", "why"),
    [
        (["--name"], "--name needs the name of a Mac"),
        (["--name", "desktop"], "--name needs the URL"),
        ([URL, URL], "there can be only one repo"),
        ([URL, "--no-confirm"], "there is no option --no-confirm"),
    ],
)
def test_wrong_usage_is_said_before_anything_runs(mac: NewMac, arguments: list[str], why: str) -> None:
    done = mac.run(*arguments)
    assert done.returncode == 2 and f"setup: error: {why}" in done.stderr
    assert mac.called() == []


@pytest.mark.parametrize(
    ("made_up", "why"),
    [
        ({"SYSTEM": "Darwin x86_64"}, "kitroll needs a Mac with Apple silicon, and this is Darwin x86_64"),
        ({"SYSTEM": "Linux aarch64"}, "kitroll needs a Mac with Apple silicon, and this is Linux aarch64"),
        ({"MACOS": "15.7.3"}, "kitroll needs macOS 26 or newer, and this Mac has 15.7.3"),
    ],
)
def test_a_mac_that_isnt_supported_is_told_so_before_anything_runs(
    mac: NewMac, made_up: dict[str, str], why: str
) -> None:
    done = mac.run(URL, **made_up)
    assert done.returncode == 1 and f"setup: error: {why}" in done.stderr
    assert mac.called() == [] and done.stdout == ""


@pytest.mark.parametrize("macos", ["26", "27.2.1", "28.0", "100.1"])
def test_a_newer_macos_doesnt_stop_it(mac: NewMac, macos: str) -> None:
    mac.with_full_disk_access()
    assert mac.run(URL, MACOS=macos).returncode == 0


def test_without_a_terminal_it_changes_nothing(mac: NewMac) -> None:
    mac.calls.touch()
    command = ["/bin/bash", "-c", mac.script(), "setup", URL]
    done = subprocess.run(command, env=mac.env, stdin=subprocess.DEVNULL, capture_output=True, text=True)
    assert done.returncode == 1 and "run it in a terminal" in done.stderr
    assert mac.called() == []


def test_a_download_that_was_cut_off_runs_nothing(mac: NewMac) -> None:
    lines = mac.script().splitlines(keepends=True)
    assert lines[-1] == 'main "$@"\n'
    for end in range(0, len(lines), 10):
        command = ["/bin/bash", "-c", "".join(lines[:end]), "setup", URL]
        mac.calls.touch()
        at_a_terminal(command, "y\n", env=mac.env, cwd=mac.home)
        assert mac.calls.read_text() == ""


def test_shellcheck_finds_nothing() -> None:
    done = subprocess.run(["shellcheck", str(SCRIPT)], capture_output=True, text=True)
    assert done.returncode == 0, done.stdout


def test_what_it_installs_is_pinned() -> None:
    assert PINNED
    assert re.fullmatch(rf"git\+{re.escape(OWN_REPO)}@[0-9a-f]{{40}}", PINNED[1])
    python = (ROOT / ".python-version").read_text().strip()
    assert f"\nPYTHON={python} " in SCRIPT.read_text(encoding="utf-8")
