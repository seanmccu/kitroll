"""A stand-in for what macOS knows of what somebody allowed, for the tests: its record of the permissions, a database in
a folder of the test's own, and the program that lists the system extensions."""

import sqlite3
from collections.abc import Mapping, Sequence
from contextlib import closing
from pathlib import Path

from kitroll.runner import Completed

LIST = "systemextensionsctl list"
HEADING = (
    "--- com.apple.system_extension.{} (Go to 'System Settings > General > Login Items & Extensions > {}' to modify "
    "these system extension(s))"
)
COLUMNS = "enabled\tactive\tteamID\tbundleID (version)\tname\t[state]"
# The columns that macOS 27.2.1 makes, as far as they need a value or are read
TABLE = """
CREATE TABLE access (service TEXT NOT NULL, client TEXT NOT NULL, client_type INTEGER NOT NULL,
auth_value INTEGER NOT NULL, auth_reason INTEGER NOT NULL, auth_version INTEGER NOT NULL,
indirect_object_identifier TEXT NOT NULL DEFAULT 'UNUSED',
PRIMARY KEY (service, client, client_type, indirect_object_identifier))
"""
REFUSED, UNKNOWN, ALLOWED, LIMITED = range(4)


def extension(identifier: str, name: str, state: str = "activated enabled", version: str = "1.2/3") -> str:
    """A line about an extension, as macOS prints it."""
    on = "*" if state == "activated enabled" else ""
    active = "*" if state.startswith("activated") else ""
    return f"{on}\t{active}\tABCDE12345\t{identifier} ({version})\t{name}\t[{state}]"


def listing(**categories: Sequence[str]) -> str:
    """What the program prints, with these lines in each category."""
    lines = [f"{sum(map(len, categories.values()))} extension(s)"]
    for category, extensions in categories.items():
        lines += [HEADING.format(category, "Extensions"), COLUMNS, *extensions]
    return "".join(f"{line}\n" for line in lines)


class Privacy:
    def __init__(self, folder: Path) -> None:
        self.record = folder / "TCC.db"
        self.printed = listing()

    def allow(self, service: str, client: str, value: int = ALLOWED, *, client_type: int = 0) -> None:
        """Put a permission in the record, or change it."""
        self.change(
            "INSERT OR REPLACE INTO access (service, client, client_type, auth_value, auth_reason, auth_version) "
            "VALUES (?, ?, ?, ?, 4, 1)",
            service,
            client,
            client_type,
            value,
        )

    def change(self, statement: str, *values: object) -> None:
        new = not self.record.exists()
        with closing(sqlite3.connect(self.record)) as record, record:
            if new:
                record.execute(TABLE)
            record.execute(statement, values)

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
        # Nothing else, and above all nothing that removes one
        assert " ".join(args) == LIST, f"kitroll may not run {args}"
        return Completed(0, self.printed.encode(), "")
