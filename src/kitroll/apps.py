"""Apps and command-line tools, the part of a Mac's setup that Homebrew installs: its own, and what it installs through
others, such as the App Store and uv. In a Mac's folder they are in a Brewfile, Homebrew's own format, one on a line."""

import re
import shutil
from collections.abc import Iterator, Sequence
from pathlib import Path

from kitroll import files
from kitroll.errors import KitrollError
from kitroll.parts import Item, Result
from kitroll.runner import Runner

FILE = "Brewfile"
# A kind, a name and perhaps options, as in: cask "you/tap/viewer", trusted: true
LINE = re.compile(r'([a-z]+) "((?:[^"\\]|\\.)+)"(?:, .+)?')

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

    def __init__(self, runner: Runner) -> None:
        self._runner = runner

    def read(self) -> list[Item]:
        dump = ["brew", "bundle", "dump", "--no-describe", "--file=-"]
        # An update of Homebrew takes long, and status doesn't use the network
        done = self._runner.run(dump, env={"HOMEBREW_NO_AUTO_UPDATE": "1"})
        return _items(done.stdout.decode("utf-8", "replace"), "what brew bundle dump printed")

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

    def load(self, folder: Path) -> list[Item]:
        path = folder / FILE
        return _items(path.read_text(encoding="utf-8"), str(path)) if path.exists() else []

    def store(self, folder: Path, items: Sequence[Item]) -> None:
        if items:
            files.replace(folder / FILE, _text(items).encode(), 0o644)
        else:
            (folder / FILE).unlink(missing_ok=True)

    def gaps(self) -> dict[str, str]:
        return {}

    def why_unsure(self, item: Item) -> str | None:
        programs = ASKED.get(_kind(item), ())
        if not programs or any(shutil.which(program) for program in programs):
            return None
        return f"kitroll can't tell whether it is on this Mac, since {programs[0]} isn't on the PATH"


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


def _not_installed(item: Item, printed: str) -> KitrollError:
    """The error for an item that isn't here after an install, with the lines that may say why."""
    last = item.name.partition(" ")[2].rpartition("/")[2]  # without its tap
    name = re.compile(rf"(?<![\w.-]){re.escape(last)}(?![\w-])")
    # Homebrew says which ones failed at the end, without the reason
    lines = [line.strip() for line in printed.splitlines() if not line.endswith("has failed!")]
    about = [line for line in lines if name.search(line) and re.search("error|fail|unavailable", line, re.IGNORECASE)]
    why = (about or [line for line in lines if line.startswith("Error")])[-REASONS:]
    hint = " (is somebody signed in to the App Store?)" if _kind(item) == "mas" else ""
    return KitrollError(f"Homebrew didn't install it{hint}", unlogged=":\n" + "\n".join(why) if why else "")
