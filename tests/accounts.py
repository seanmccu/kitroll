"""An account on a Mac for the tests of macOS's settings, and what they do with it."""

from collections.abc import Mapping, Sequence
from pathlib import Path

from defaults import Defaults

from kitroll.compare import compare, still_waiting, store
from kitroll.macos_settings import MacosSettings
from kitroll.parts import Item, Result
from kitroll.runner import Completed


class Account(Defaults):
    """The settings of an account, and every command that kitroll ran."""

    def __init__(self, home: Path) -> None:
        super().__init__(home)
        self.home, self.ran = home, list[list[str]]()

    def run(
        self,
        args: Sequence[str],
        *,
        input: bytes = b"",
        env: Mapping[str, str] | None = None,
        cwd: Path | None = None,
        timeout: float | None = None,
        check: bool = True,
    ) -> Completed:
        self.ran.append(list(args))
        return super().run(args, input=input, check=check)


def save(mac: Account, folder: Path, waiting: Mapping[str, str] | None = None) -> dict[str, str]:
    """Save this Mac to its folder, and return what waits."""
    found = compare([MacosSettings(mac)], folder, [], waiting if waiting is not None else {})
    store(found, folder)
    return still_waiting(found)


def to_do(mac: Account, folder: Path) -> list[Item]:
    (comparison,) = compare([MacosSettings(mac)], folder, [], None)
    return [change.saved for change in comparison.differences if change.saved]


def restore(mac: Account, folder: Path) -> dict[str, Result]:
    results = list(MacosSettings(mac).restore(to_do(mac, folder)))
    assert len({result.name for result in results}) == len(results)
    return {result.name: result for result in results}
