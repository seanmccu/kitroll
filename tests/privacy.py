"""A stand-in for macOS's record of the permissions, a database in the home folder of the test's own, and what macOS
prints about system extensions, for the tests."""

import sqlite3
from collections.abc import Sequence
from contextlib import closing
from pathlib import Path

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


def extension(identifier: str, state: str = "activated enabled", version: str = "1.2/3") -> str:
    """A line about an extension, as macOS prints it."""
    on = "*" if state == "activated enabled" else ""
    active = "*" if state.startswith("activated") else ""
    return f"{on}\t{active}\tABCDE12345\t{identifier} ({version})\tMade-up Extension\t[{state}]"


def listing(**categories: Sequence[str]) -> str:
    """What the program prints, with these lines in each category."""
    lines = [f"{sum(map(len, categories.values()))} extension(s)"]
    for category, extensions in categories.items():
        lines += [HEADING.format(category, "Extensions"), COLUMNS, *extensions]
    return "".join(f"{line}\n" for line in lines)


class Privacy:
    """The record of a Mac where the only one with a permission is what runs over SSH, which is no app. What reads it
    has Full Disk Access, so no record is empty."""

    def __init__(self, home: Path) -> None:
        self.record = home / ".permissions.db"
        if not self.record.exists():
            self.change(TABLE)
            self.allow("kTCCServiceSystemPolicyAllFiles", "/usr/libexec/sshd-keygen-wrapper", client_type=1)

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
        with closing(sqlite3.connect(self.record)) as record, record:
            record.execute(statement, values)

    def protect(self) -> None:
        """As without Full Disk Access."""
        self.record.chmod(0)

    def unprotect(self) -> None:
        self.record.chmod(0o600)
