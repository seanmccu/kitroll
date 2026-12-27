"""Apps and command-line tools, the part of a Mac's setup that Homebrew installs: its own, and what it installs through
others, such as the App Store and uv. In a Mac's folder they are in a Brewfile, Homebrew's own format, one on a line.

An app that was installed by hand is saved as the cask that Homebrew has for it. If it has none, the app is a download
in checklist.toml, which is left to a person."""

import os
import re
import shutil
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import replace
from pathlib import Path

from kitroll import files, toml_file
from kitroll.casks import Cask, app_store_apps_in, apps_in, find_cask, read_renames, read_tap_casks
from kitroll.errors import KitrollError
from kitroll.machine_file import MachineFile
from kitroll.parts import Commands, Item, Need, Place, Result, Step, printable
from kitroll.runner import Completed, Runner
from kitroll.settings import has_credentials

FILE = "Brewfile"
CHECKLIST, DOWNLOAD = "checklist.toml", "download"  # the file, and the table in it
# Not ~/Applications too: it has helpers that other apps make, and nobody has to install those
APPLICATIONS = Path("/Applications")
# Where tools with an installer of their own go, and where those are that uv put there
TOOLS, UVS_OWN = Path(".local/bin"), Path(".local/share/uv")
# kitroll is a tool of uv itself. setup.sh installs it, and a restore that runs must not put an older one in its place
ITSELF = "uv kitroll"
REFUSED = "Brewfile line"  # how the name of a line that kitroll doesn't take starts
WEB_PAGE = re.compile(r"https?://[^/\s]\S*", re.IGNORECASE)
# As macOS's own notification about updates has it, in macOS 27.2.1. The window has the sign-in too
APP_STORE = Place("the App Store", "macappstore://showUpdatesPage")
# Without a sign-in, mas opens a window for it and waits, also after a Cancel there, and so does everything after it.
# Neither mas nor macOS says whether somebody is signed in
SIGNED_IN = Need(
    "Is somebody signed in to the App Store on this Mac? If not, its apps wait, and the rest goes on.",
    "somebody has to sign in to the App Store first. Then run kitroll restore at a terminal, and say yes to its "
    "question",
)

# The programs that Homebrew asks for what it doesn't install itself, by the kind of line. One of them is enough.
# Without any, it leaves the kind out and says nothing
ASKED = {
    "cargo": ("cargo",),
    "go": ("go",),
    "krew": ("kubectl-krew",),
    "mas": ("mas",),
    "npm": ("npm",),
    "uv": ("uv",),
    "vscode": ("code", "codium", "cursor", "code-insiders"),
}

# A Brewfile is Ruby, so a line can be code. These are the lines that brew bundle dump writes on a Mac, as of Homebrew
# 7.0.22 (dump in its bundle folder), and kitroll takes no other.
# What a text can have in it: no #{...}, #$ or #@, which Ruby fills in
IN_TEXT = r'[^"\\#]|\\.|#(?![{$@])'
TEXT = f'"(?:{IN_TEXT})*"'
TEXTS = rf"\[{TEXT}(?:, {TEXT})*\]"
# Homebrew writes this in the place of the token itself, if a tap's address has it
VARIABLE = "HOMEBREW_GITHUB_API_TOKEN"
TOKEN = rf'#\{{ENV\.fetch\("{VARIABLE}"\)\}}'
# What Homebrew says if it doesn't have the variable. It has read none of the lines then
NO_TOKEN = f'key not found: "{VARIABLE}"'
# The sign-in in an address that is only that, perhaps with a user, and with what GitHub takes for a password
ONLY_TOKEN = re.compile(rf"(?<=://)(?:[^:/@]*:)?{TOKEN}(?::x-oauth-basic)?@")
SIGN_IN = re.compile(rf'(\w+://)(?:{TOKEN}|\\.|[^/?#"\\])*@')  # any, up to its end


def _options(*options: str) -> str:
    return f"(?:, (?:{'|'.join(options)}))*"


def _table(entry: str) -> str:
    return rf"\{{ {entry}(?:, {entry})* \}}"


# What comes after the name, by the kind of line
AFTER = {
    "brew": _options(
        f"args: {TEXTS}", "restart_service: :changed", "link: (?:true|false)", "pin: true", "trusted: true"
    ),
    "cargo": _options(f"source: {TEXT}"),
    "cask": _options(f"args: {_table(f'(?:[a-z0-9_]+dir|language): {TEXT}')}", "pin: true", "trusted: true"),
    "go": "",
    "krew": "",
    "mas": ", id: [1-9][0-9]*",  # without it, Homebrew takes none of the lines
    "npm": "",
    "tap": f'(?:, "(?:{IN_TEXT}|{TOKEN})*")?'
    + _options("trusted: true", f"trusted: {_table(f'(?:formulae|casks|commands): {TEXTS}')}"),
    "uv": _options(f"with: {TEXTS}", f"source: {TEXT}"),
    "vscode": "",
}
LINES = {kind: re.compile(f'{kind} "((?:{IN_TEXT})+)"({after})') for kind, after in AFTER.items()}

# mas asks Spotlight. It leaves out what that has no entry for yet, such as after an upgrade of macOS, and ends with 0
NOT_LISTED = "mas doesn't list it, but /Applications has apps from the App Store that macOS may not have indexed yet"
REASONS = 3  # how many lines of what Homebrew printed say why it didn't install something


class Apps:
    noun = "app"

    def __init__(self, home: Path, runner: Runner, choices: MachineFile, casks: Callable[[], Sequence[Cask]]) -> None:
        """casks gives all of Homebrew's own."""
        self._home, self._runner, self._choices, self._casks = home, runner, choices, casks
        self._gaps: dict[str, str] = {}  # what the last read saw and left out
        self._saved: list[Item] = []  # what the last load found
        # What the last read saw of the App Store: the apps in /Applications, and whether mas listed any
        self._store_apps, self._mas_lists_any = set[str](), False

    def commands(self) -> Mapping[str, Commands]:
        return {}

    def read(self) -> list[Item]:
        self._gaps = {}
        dump = ["brew", "bundle", "dump", "--no-describe", "--file=-"]
        # An update of Homebrew takes long, and status doesn't use the network
        done = self._runner.run(dump, env={"HOMEBREW_NO_AUTO_UPDATE": "1"})
        listed = []
        for number, line in _lines(done.stdout.decode("utf-8", "replace")):
            item = _item(line)
            if item is None:  # to leave it out would look like it is gone
                where = "what brew bundle dump printed"
                raise KitrollError(f"{where}: kitroll doesn't understand line {number}", unlogged=f": {_shown(line)}")
            if item.name == ITSELF:
                continue
            if not item.to_remove:
                listed.append(item)
                continue
            how = "install it again from the address without it"
            if _kind(item) == "tap":
                clone = f'"$(brew --repository {_name(item)})"'
                how = f"set the address without it: git -C {clone} remote set-url origin <address>"
            self._gaps[item.name] = (
                "its address has a sign-in in it, which can be a secret, so that isn't saved. Let git sign in by "
                f"itself, and {how}"
            )
            # If the folder has it by another address, that is no reason to take it out
            listed += [saved for saved in self._saved if saved.name == item.name and not saved.to_remove]
        by_hand = list(self._by_hand([_name(item) for item in listed if _kind(item) == "cask"]))
        self._find_tools()
        self._store_apps = app_store_apps_in(APPLICATIONS)
        self._mas_lists_any = any(_kind(item) == "mas" for item in listed)
        return self._as_saved(listed + by_hand)

    def _as_saved(self, here: Sequence[Item]) -> list[Item]:
        """What is here, by the names that the folder has for it. Something can have another name by now: Homebrew
        installs it by the old one all the same, and lists it by the new one.

        The names in the folder never change by themselves, since what waits is on the waiting list by those."""
        found = {item.name: item for item in here}
        missing = [item for item in self._saved if item.name not in found]
        # Only if it is needed, since that file is large
        renames = read_renames(self._runner) if any(_kind(item) in ("brew", "cask") for item in missing) else {}
        by_id = {item.shown: item for item in here if _kind(item) == "mas"}  # all that is shown of one is its id
        others = set[str]()
        for item in missing:
            if _kind(item) == "mas" and (now := by_id.get(item.shown)):
                found[item.name] = item
            elif now := found.get(renames.get(item.name, "")):
                found[item.name] = replace(
                    now, name=item.name, value=_start(item) + str(now.value).removeprefix(_start(now))
                )
            else:
                continue
            others.add(now.name)
        names = {item.name for item in self._saved}
        return [item for item in found.values() if item.name not in others or item.name in names]

    def _by_hand(self, installed: Sequence[str]) -> Iterator[Item]:
        """The apps that Homebrew didn't install. installed has the casks that it did."""
        apps = apps_in(APPLICATIONS)
        for app in apps:
            if app.from_app_store and not shutil.which("mas"):
                self._gaps[f"mas {app.name}"] = "it is from the App Store. To keep it, run brew install mas"
        others = [app for app in apps if not app.from_app_store]
        if not others:
            return
        from_taps = [token for token in installed if "/" in token]
        casks = [*self._casks(), *read_tap_casks(self._runner, from_taps)]
        for app in others:
            token = find_cask(app, casks, installed)
            if token in installed:
                continue
            if token:
                yield Item(f"cask {token}", f'cask "{token}"')
            elif app.identifier:
                yield self._download(app.identifier, app.name)
                if not self._page(app.identifier):
                    self._gaps[f"app {app.identifier}"] = (
                        f"Homebrew doesn't have {app.name}, so only its name is saved. Add the page to get it from, as "
                        f'download under [app."{app.identifier}"] in kitroll.toml'
                    )
            else:
                self._gaps[f"app {app.name}"] = "Homebrew doesn't have it, and its Info.plist has no identifier"

    def _find_tools(self) -> None:
        """Name the tools that nothing else accounts for. A link out of the home folder is to Homebrew's or an app's."""
        folder, home = self._home / TOOLS, self._home.resolve()
        for path in sorted(folder.iterdir()) if folder.is_dir() else []:
            real = path.resolve()
            known = not real.is_relative_to(home) or real.is_relative_to(home / UVS_OWN)
            if known or str(TOOLS / path.name) in self._choices.files:
                continue
            if real.is_file() and os.access(real, os.X_OK):
                self._gaps[f"tool {path.name}"] = (
                    "Homebrew didn't install it. To keep it, get it from there, or if it is a script of yours, add "
                    f"{TOOLS / path.name} to files in kitroll.toml"
                )

    def _page(self, identifier: str) -> str | None:
        app = self._choices.apps.get(identifier)
        return app.download if app else None

    def _download(self, identifier: str, name: str) -> Item:
        """An app that a person has to download. Only its identifier counts: the name can change with a version."""
        page = self._page(identifier)
        about = f"from {page}" if page else "from a page that kitroll.toml doesn't name"
        return Item(f"app {identifier}", shown=name, step=Step(f"download {name}", about, _web_page(page or "")))

    def to_close(self, items: Sequence[Item]) -> Sequence[str]:
        return ()

    def restore(self, items: Sequence[Item]) -> Iterator[Result]:
        """The apps from the App Store come last, and by themselves: if mas waits for something there, the others are
        done, and not lost to a Ctrl+C."""
        for from_store in (False, True):
            if some := [item for item in items if (_kind(item) == "mas") == from_store]:
                yield from self._get(some)

    def _get(self, items: Sequence[Item]) -> Iterator[Result]:
        """Homebrew gets a list of only these: what else is here isn't its business now.

        So never with brew bundle install. That one can be set to uninstall what isn't on its list, with a variable or
        in one of Homebrew's own files. An install before a check never does."""
        done, without = self._install(items), list[Item]()
        if NO_TOKEN in done.stderr:  # only Homebrew can tell, since the variable can be in a file of its own too
            without = [item for item in items if re.search(TOKEN, str(item.value))]
            done = self._install([item for item in items if item not in without])
        here = {item.name: item.value for item in self.read()}
        for item in items:
            if item.name not in here and item in without:
                problem = (
                    f"its address has {VARIABLE} in it, and that isn't set here. Homebrew needs it to get this tap"
                )
                yield Result(item.name, KitrollError(problem))
            elif item.name not in here:
                yield Result(item.name, _not_installed(item, done.stderr))
            elif here[item.name] != item.value:
                yield Result(item.name, KitrollError("it is on this Mac, but not in the way that was saved"))
            else:
                yield Result(item.name)

    def _install(self, items: Sequence[Item]) -> Completed:
        install = ["brew", "bundle", "check", "--install", "--no-upgrade", "--file=-"]
        return self._runner.run(install, input=_text(items).encode(), check=False)

    def replaced(self, items: Sequence[Item]) -> Sequence[Item]:
        return ()

    def to_do(self, waits: Sequence[tuple[Item, str]]) -> Mapping[str, Step]:
        """Nothing says whether somebody is signed in to the App Store. So it is a step for as long as an app from there
        waits, whatever the reason."""
        return {
            item.name: Step("sign in to the App Store", f"to get {_name(item)}", APP_STORE, then_restore=True)
            for item, _ in waits
            if _kind(item) == "mas"
        }

    def load(self, folder: Path) -> list[Item]:
        path, checklist = folder / FILE, folder / CHECKLIST
        lines = _lines(path.read_text(encoding="utf-8")) if path.exists() else ()
        items = [_item(line) or _refused(number, line) for number, line in lines]
        items = [item for item in items if item.name != ITSELF or item.to_remove]
        downloads = (toml_file.read(checklist) or {}).get(DOWNLOAD, {})
        if not isinstance(downloads, dict) or not all(isinstance(name, str) for name in downloads.values()):
            raise KitrollError(f"{checklist}: {DOWNLOAD} must be a table with a name for each app")
        self._saved = items + [self._download(identifier, name) for identifier, name in downloads.items()]
        return self._saved

    def store(self, folder: Path, items: Sequence[Item]) -> None:
        downloads = {_name(item): item.shown for item in items if _kind(item) == "app"}
        files.replace_or_remove(folder / FILE, _text([item for item in items if _kind(item) != "app"]))
        checklist = folder / CHECKLIST
        text = checklist.read_text(encoding="utf-8") if checklist.exists() else ""
        files.replace_or_remove(checklist, toml_file.with_table(text, DOWNLOAD, downloads))

    def gaps(self) -> dict[str, str]:
        return self._gaps

    def protected(self, items: Sequence[Item]) -> Sequence[str]:
        return ()

    def why_unsure(self, item: Item) -> str | None:
        if item.name.startswith(REFUSED) and item.step:
            return item.step.text  # or a save would take the line out of the folder
        programs = ASKED.get(_kind(item), ())
        if programs and not any(shutil.which(program) for program in programs):
            return f"kitroll can't tell whether it is on this Mac, since {programs[0]} isn't on the PATH"
        if _kind(item) == "mas" and self._store_apps and (_name(item) in self._store_apps or not self._mas_lists_any):
            return NOT_LISTED
        return None

    def needs_first(self, item: Item) -> None:
        return None


def _web_page(address: str) -> Place | None:
    """What a step opens for an address in kitroll.toml. Nothing if it isn't a web page: that file can come from another
    Mac or from GitHub, and any other address could name a file or an app. Nor with a character that isn't seen, since
    the user looks at the address before it is opened."""
    return Place("this page", address) if WEB_PAGE.fullmatch(address) and address.isprintable() else None


def _lines(text: str) -> Iterator[tuple[int, str]]:
    """The lines of a Brewfile that count, each with its number."""
    for number, line in enumerate(text.splitlines(), 1):
        if line.strip() and not line.strip().startswith("#"):
            yield number, line.strip()


def _item(line: str) -> Item | None:
    """The item of a line, with what Homebrew is told about it, such as a tap's address. One with a sign-in in it may
    not be saved. None if brew bundle dump writes no such line."""
    kind = line.partition(" ")[0]
    found = LINES[kind].fullmatch(line) if kind in LINES else None
    if found is None:
        return None
    name, shown = re.sub(r"\\(.)", r"\1", found[1]), _shown(found[2].removeprefix(", "))
    if _without_sign_ins(line) == line:
        return Item(f"{kind} {name}", line, shown, need=SIGNED_IN if kind == "mas" else None)
    name = _without_sign_ins(name)
    about = "since its address in the settings repo has a sign-in in it. Let git sign in, and leave that out"
    step = Step(f"{'tap' if kind == 'tap' else 'install'} {name} yourself", about)
    return Item(f"{kind} {name}", line, shown, step=step, to_remove=True)


def _without_sign_ins(text: str) -> str:
    """A line or a part of it without what could be a secret in an address, wherever that is. A reference to a token is
    none."""

    def without(found: re.Match[str]) -> str:
        secret = has_credentials(re.sub(TOKEN, "token", ONLY_TOKEN.sub("", found[0])))
        return f"{found[1]}***@" if secret else found[0]

    return SIGN_IN.sub(without, text)


def _shown(text: str) -> str:
    return _without_sign_ins(printable(text))


def _start(item: Item) -> str:
    """The start of the line of a cask or formula, up to its options."""
    return f'{_kind(item)} "{_name(item)}"'


def _refused(number: int, line: str) -> Item:
    """A line in the settings repo that kitroll doesn't take. It is left to a person and never gets to Homebrew, and
    the rest goes on without it."""
    why = f"since a Brewfile can run commands, and line {number} isn't one that brew bundle dump writes"
    step = Step("fix the Brewfile in the settings repo", why)
    return Item(f"{REFUSED} {number}", line, _shown(line), step=step)


def _text(items: Sequence[Item]) -> str:
    return "".join(f"{item.value}\n" for item in items)


def _kind(item: Item) -> str:
    return item.name.partition(" ")[0]


def _name(item: Item) -> str:
    return item.name.partition(" ")[2]


def _not_installed(item: Item, printed: str) -> KitrollError:
    """The error for an item that isn't here after an install, with the lines that may say why."""
    last = _name(item).rpartition("/")[2]  # without its tap
    name = re.compile(rf"(?<![\w.-]){re.escape(last)}(?![\w-])")
    # Homebrew says which ones failed at the end, without the reason
    lines = [line.strip() for line in printed.splitlines() if not line.endswith("has failed!")]
    about = [line for line in lines if name.search(line) and re.search("error|fail|unavailable", line, re.IGNORECASE)]
    why = (about or [line for line in lines if line.startswith("Error")])[-REASONS:]
    hint = " (is somebody signed in to the App Store?)" if _kind(item) == "mas" else ""
    return KitrollError(
        f"Homebrew didn't install it{hint}", unlogged=":\n" + "\n".join(map(_shown, why)) if why else ""
    )
