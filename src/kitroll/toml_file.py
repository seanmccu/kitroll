"""Reading a TOML file, and the text of the ones kitroll writes itself: settings.toml, checklist.toml and config.toml.
Python's standard library only reads TOML.

What kitroll writes is sorted, with one item on a line, so that a change reads well in git."""

import json
import re
import tomllib
from collections.abc import Callable, Mapping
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


def with_table(text: str, name: str, items: Mapping[str, object]) -> str:
    """The text of a file with this table replaced, or taken out if items is empty: with_tables for a single one."""
    return with_tables(text, name.__eq__, {name: items})


def with_tables(
    text: str,
    is_replaced: Callable[[str], bool],
    tables: Mapping[str, Mapping[str, object]],
    notes: Mapping[str, Mapping[str, str]] | None = None,
) -> str:
    """The text of a file that kitroll wrote, or of an empty one, with these tables in the place of those that
    is_replaced says yes to, by name. The others stay as they were, with their comments.

    A value is one that fits. A table without any is left out. notes has the comment after an item, by table and key as
    in tables. One for an item that isn't there is left out."""
    # A line that starts with [ starts a table: kitroll writes a list on the line of its key
    top, *parts = re.split(r"^(?=\[)", text, flags=re.MULTILINE)
    named = [(next(iter(tomllib.loads(part))), part) for part in parts]
    kept = [(name, part) for name, part in named if not is_replaced(name)]
    new = [(name, _table(name, items, (notes or {}).get(name, {}))) for name, items in tables.items() if items]
    return _join([top, *(part for _, part in sorted(kept + new))])


def fits(value: object) -> bool:
    """Whether a value can be in a file that kitroll writes: text, a whole number, a float, true or false, or a list of
    those."""
    try:
        _value(value).encode()  # fails on text that isn't Unicode, as Python has a file name that isn't UTF-8
    except (TypeError, UnicodeEncodeError):
        return False
    return True


def quote_key(key: str) -> str:
    """A key as TOML has it: in quotes if it needs them, such as "com.apple.dock"."""
    return key if re.fullmatch(r"[A-Za-z0-9_-]+", key) else quote(key)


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
        return quote(value)
    raise TypeError


def quote(text: str) -> str:
    """Text as TOML has it, on one line. JSON escapes it the same way, but for the delete character."""
    return json.dumps(text, ensure_ascii=False).replace("\x7f", r"\u007f")
