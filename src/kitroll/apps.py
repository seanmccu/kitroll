"""Apps and command-line tools, the part of a Mac's setup that Homebrew installs: its own, and what it installs through
others, such as the App Store and uv. In a Mac's folder they are in a Brewfile, Homebrew's own format, one on a line.

An app that was installed by hand is saved as the cask that Homebrew has for it. If it has none, the app is a download
in checklist.toml, which is left to a person."""

import os
import re
import shutil
from collections.abc import Callable, Iterator, Mapping, Sequence
from pathlib import Path

from kitroll import files, toml_file
from kitroll.casks import Cask, apps_in, find_cask, read_tap_casks
from kitroll.errors import KitrollError
from kitroll.machine_file import MachineFile
from kitroll.parts import Commands, Item, Place, Result, Step
from kitroll.runner import Runner

FILE = "Brewfile"
CHECKLIST, DOWNLOAD = "checklist.toml", "download"  # the file, and the table in it
# Not ~/Applications too: it has helpers that other apps make, and nobody has to install those
APPLICATIONS = Path("/Applications")
# Where tools with an installer of their own go, and where those are that uv put there
TOOLS, UVS_OWN = Path(".local/bin"), Path(".local/share/uv")
# A kind, a name and perhaps options, as in: cask "you/tap/viewer", trusted: true
LINE = re.compile(r'([a-z]+) "((?:[^"\\]|\\.)+)"(?:, .+)?')
WEB_PAGE = re.compile(r"https?://[^/\s]\S*", re.IGNORECASE)
# As macOS's own notification about updates has it, in macOS 27.2.1. The window has the sign-in too
APP_STORE = Place("the App Store", "macappstore://showUpdatesPage")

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
REASONS = 3  # how many lines of what Homebrew printed say why it didn't install something


class Apps:
    noun = "app"

    def __init__(self, home: Path, runner: Runner, choices: MachineFile, casks: Callable[[], Sequence[Cask]]) -> None:
        """casks gives all of Homebrew's own."""
        self._home, self._runner, self._choices, self._casks = home, runner, choices, casks
        self._gaps: dict[str, str] = {}  # what the last read saw and left out

    def commands(self) -> Mapping[str, Commands]:
        return {}

    def read(self) -> list[Item]:
        self._gaps = {}
        dump = ["brew", "bundle", "dump", "--no-describe", "--file=-"]
        # An update of Homebrew takes long, and status doesn't use the network
        done = self._runner.run(dump, env={"HOMEBREW_NO_AUTO_UPDATE": "1"})
        listed = _items(done.stdout.decode("utf-8", "replace"), "what brew bundle dump printed")
        by_hand = list(self._by_hand([_name(item) for item in listed if _kind(item) == "cask"]))
        self._find_tools()
        return listed + by_hand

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

    def apply(self, items: Sequence[Item]) -> Iterator[Result]:
        """Homebrew gets a list of only these: what else is here isn't its business now.

        So never with brew bundle install. That one can be set to uninstall what isn't on its list, with a variable or
        in one of Homebrew's own files. An install before a check never does."""
        install = ["brew", "bundle", "check", "--install", "--no-upgrade", "--file=-"]
        done = self._runner.run(install, input=_text(items).encode(), check=False)
        here = {item.name: item.value for item in self.read()}
        for item in items:
            if item.name not in here:
                yield Result(item.name, _not_installed(item, done.stderr))
            elif here[item.name] != item.value:
                yield Result(item.name, KitrollError("it is on this Mac, but not in the way that was saved"))
            else:
                yield Result(item.name)

    def to_do(self, waits: Sequence[tuple[Item, str]]) -> Mapping[str, Step]:
        """Nothing says whether somebody is signed in to the App Store. So it is a step for as long as an app from there
        waits, whatever the reason."""
        return {
            item.name: Step("sign in to the App Store", f"to get {_name(item)}", APP_STORE, then_apply=True)
            for item, _ in waits
            if _kind(item) == "mas"
        }

    def load(self, folder: Path) -> list[Item]:
        path, checklist = folder / FILE, folder / CHECKLIST
        items = _items(path.read_text(encoding="utf-8"), str(path)) if path.exists() else []
        downloads = (toml_file.read(checklist) or {}).get(DOWNLOAD, {})
        if not isinstance(downloads, dict) or not all(isinstance(name, str) for name in downloads.values()):
            raise KitrollError(f"{checklist}: {DOWNLOAD} must be a table with a name for each app")
        return items + [self._download(identifier, name) for identifier, name in downloads.items()]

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
        programs = ASKED.get(_kind(item), ())
        if not programs or any(shutil.which(program) for program in programs):
            return None
        return f"kitroll can't tell whether it is on this Mac, since {programs[0]} isn't on the PATH"

    def needs_first(self, item: Item) -> None:
        return None


def _web_page(address: str) -> Place | None:
    """What a step opens for an address in kitroll.toml. Nothing if it isn't a web page: that file can come from another
    Mac or from GitHub, and any other address could name a file or an app. Nor with a character that isn't seen, since
    the user looks at the address before it is opened."""
    return Place("this page", address) if WEB_PAGE.fullmatch(address) and address.isprintable() else None


def _items(text: str, where: str) -> list[Item]:
    """The items of a Brewfile."""
    items = []
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        found = LINE.fullmatch(line.strip())
        if found is None:
            raise KitrollError(f"{where}: kitroll doesn't understand line {number}", unlogged=f": {line}")
        name = re.sub(r"\\(.)", r"\1", found[2])
        items.append(Item(f"{found[1]} {name}", line.strip()))
    return items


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
    return KitrollError(f"Homebrew didn't install it{hint}", unlogged=":\n" + "\n".join(why) if why else "")
