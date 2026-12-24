"""Reading a TOML file, and the text of the ones kitroll writes itself: settings.toml, checklist.toml and config.toml.
Python's standard library only reads TOML.

What kitroll writes is sorted, with one item on a line, so that a change reads well in git."""

import json
import re
import tomllib
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from kitroll.errors import KitrollError, SettingsError


def read(path: Path) -> dict[str, Any] | None:
    """What is in the file, or None if there is no such file."""
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except OSError as e:
        raise SettingsError([f"can't read {path}: {e.strerror or e}"]) from e
    except UnicodeDecodeError as e:
        raise SettingsError([f"{path} isn't UTF-8 text: save it as UTF-8"]) from e
    except tomllib.TOMLDecodeError as e:
        raise SettingsError([f"{path} isn't valid TOML: {e}"]) from e


def dump(tables: Mapping[str, Mapping[str, object]], notes: Mapping[str, Mapping[str, str]] | None = None) -> str:
    """The text of a file with these tables. A value is text, a whole number, a float, true or false, or a list of
    those. notes has the comment after an item, by table and key as in tables. One for an item that isn't there is left
    out."""
    notes = notes or {}
    return _join([_table(name, tables[name], notes.get(name, {})) for name in sorted(tables)])


def with_table(text: str, name: str, items: Mapping[str, object]) -> str:
    """The text of a file that dump wrote, with this table replaced, or taken out if items is empty. The other tables
    stay as they were, with their comments."""
    # A line that starts with [ starts a table: dump writes a list on the line of its key
    top, *parts = re.split(r"^(?=\[)", text, flags=re.MULTILINE)
    tables = [(next(iter(tomllib.loads(part))), part) for part in parts]
    tables = [(other, part) for other, part in tables if other != name]
    if items:
        tables.append((name, _table(name, items, {})))
    return _join([top, *(part for _, part in sorted(tables))])


def quote_key(key: str) -> str:
    """A key as TOML has it: in quotes if it needs them, such as "com.apple.dock"."""
    return key if re.fullmatch(r"[A-Za-z0-9_-]+", key) else _quote(key)


def _join(parts: list[str]) -> str:
    """The parts of a file, with a blank line between them."""
    return "\n".join(f"{part.strip()}\n" for part in parts if part.strip())


def _table(name: str, items: Mapping[str, object], notes: Mapping[str, str]) -> str:
    lines = [f"[{quote_key(name)}]"]
    for key in sorted(items):
        try:
            line = f"{quote_key(key)} = {_value(items[key])}"
            line.encode()  # fails on text that isn't Unicode, as Python has a file name that isn't UTF-8
        except (TypeError, UnicodeEncodeError):
            # Without the cause, which can quote the value
            raise KitrollError(
                f"can't write {quote_key(key)} in [{quote_key(name)}] as TOML: it isn't Unicode text, a number, "
                "true or false, or a list of those"
            ) from None
        # A comment ends with its line, and can't have control characters
        note = re.sub(r"[\x00-\x1f\x7f]+", " ", notes.get(key, ""))
        lines.append(f"{line}  # {note}" if note else line)
    return "\n".join(lines)


def _value(value: object) -> str:
    if isinstance(value, list):
        return f"[{', '.join(map(_single, value))}]"
    return _single(value)


def _single(value: object) -> str:
    """A value that isn't a list."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int | float):
        return str(value)  # Python writes them as TOML does, with inf and nan
    if isinstance(value, str):
        return _quote(value)
    raise TypeError


def _quote(text: str) -> str:
    """Text as TOML has it, on one line. JSON escapes it the same way, but for the delete character."""
    return json.dumps(text, ensure_ascii=False).replace("\x7f", r"\u007f")
