"""Made-up apps, for the tests."""

import plistlib
from pathlib import Path


def install(folder: Path, name: str, identifier: object, *, from_app_store: bool = False) -> Path:
    """Put an app in a folder, as if somebody had dragged it there."""
    contents = folder / f"{name}.app/Contents"
    contents.mkdir(parents=True)
    (contents / "Info.plist").write_bytes(plistlib.dumps({"CFBundleIdentifier": identifier}))
    if from_app_store:
        (contents / "_MASReceipt").mkdir()
    return contents.parent
