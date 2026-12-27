"""The rules that say which stored values of an app are left out of a save: the app's own state, and anything that may
be private. An app's settings, its state and its secrets are all in one place, and nothing there says which is which. So
the rules go by names and values, the same for every app, and know no app by name.

A wrong rule loses a setting or saves too much, so whoever calls this logs what was left out, with the reason."""

import json
import math
import re
from collections.abc import Iterator
from contextlib import suppress
from dataclasses import dataclass
from datetime import datetime

STATE, PRIVATE = "the app's own state", "may be private"  # the reasons
NO_NAME = "a setting whose name may be private"
NOT_SHOWN = "a setting without a name that can be shown"

# The rules for names see them as words in lower case with - between them: MainWindowFrame is main-window-frame. So
# "count" isn't found in "account", and no rule depends on how an app writes its names
WORD = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+|[=:]")

# Left out whatever the value is
SECRET = (
    # What signs somebody in. "author" isn't one of them
    r"token|secret|pass-?(word|code|phrase|key)|passwd|\bpwd\b|credential|cookie|auth(?!or(?!i))|api-?key"
    # Only as the last word of a name, since passThrough is none. In a text, what it stands for comes after it
    r"|\bpass(?=$|-[=:])"
    # What was paid for, and Paddle, which sells apps and keeps the license
    r"|licen[cs]|serial|registration|purchase|receipt|\bpaddle\b"
    r"|\b(registered|reg|activation|unlock)-?(to|name|code)\b"
    # Who somebody is
    r"|account|e-?mail|phone-?number|full-?name|\buser-?(name|id|info)s?\b|\buser$"
)
SECRET_NAME = re.compile(SECRET)
# The same words in a text, with what they stand for: a header, a part of a URL, or a variable in a command
SECRET_IN_TEXT = re.compile(rf"({SECRET})[a-z]*(-key)?-[=:]-")
# Which person, Mac or place it is. Left out unless it is a switch: on or off says none of that, and these are in the
# names of real settings too
WHICH_ONE = re.compile(
    r"profile|private|session|identifier|\b[ug]uid|latitude|longitude"
    r"|\b(device|machine|hardware|client|install|installation|anonymous|distinct|tracking)-?id\b"
)
# "key" can be a secret one or one on the keyboard. The names of those are short
KEY = re.compile(r"\bkeys?$")
KEYBOARD_KEY = 10

# How a sign-in looks, in any name or text: an e-mail address, and a URL with a user in it
ADDRESS = re.compile(r"[\w.+-](@|%40)[\w-]+(\.[\w-]+)+|://[^\s/?#@]*@")
# Text long enough to be a key of some kind, with the characters that base64 has. A / is one of them
LONG = 20
RUN = re.compile(rf"[\w+/=-]{{{LONG},}}", re.ASCII)
# Words in a text are a few letters long. In random text, upper case, lower case and digits change all the time, or
# never do, if it has only one of them
PIECE = re.compile(r"[A-Z]?[a-z]+|[A-Z]+|\d+")
PIECES = (3.25, 15)  # how long they are on average, in anything that isn't random
CHANGE = re.compile(r"[A-Za-z](?=\d)|\d(?=[A-Za-z])")
CHANGES = 5  # how often random text changes between letters and digits, at least. A name with two numbers in it has 4

# What System Settings writes there when somebody chooses it for this one app: shortcuts for its menu items, and its
# language. So nothing else about them counts, such as a menu item with the word Password in its title
SHORTCUTS = "NSUserKeyEquivalents"
CHOSEN = (SHORTCUTS, "AppleLanguages")
# What macOS and shared frameworks keep in an app's settings by themselves: windows and panels (NS), and updates (SU is
# Sparkle, and Squirrel). Their switches too: many apps have the same ones, which nobody chose. Only with these
# capitals, since an app can have a setting of its own such as appleMusicVolume
FRAMEWORK = re.compile(r"(NS|SU|Apple|WebKit|Squirrel)[A-Z]|com\.apple\.")
# What the app did, showed or asked once, whatever the value is. Another Mac should see it for itself
HAPPENED = re.compile(
    r"\b(did|was|already|shown|seen|dismissed|launched|asked|prompted|agreed|accepted|intro)\b"
    r"|\b(migrat|onboard)|\bfirst-?(run|launch|start|use)\b|\bhas-(been|completed|finished|run)\b|^last"
    r"|\bupdates?-?(found|available)\b"
)
# Left out unless it is a switch, which can't be any of these. In its name they say what it is about, as in
# reopenLastWindow and showItemCount
MEASURED = re.compile(
    # Where a window is and what is open in it
    r"\bwindows?\b|\bselected\b|\bframes?$|\b(column|sidebar)-?widths?$"
    # When something was, and what was kept from then
    r"|\bdates?$|time-?stamp|\blast\b|\brecent|\bcached\b|\bcaches?$"
    # Counters and versions, which go up by themselves
    r"|\bcount(er)?s?$|\bnumber-of\b|\bhigh-water\b|\bversion$|\bbuild(-number)?$"
    r"|\banalytics\b|\btelemetry\b|\busage\b|\bstatistics?\b"
)
# A moment as seconds since 2001 or 1970, as many apps keep it: from 2016 to 2033. A size can be as large, but is whole
MOMENT = (5e8, 2e9)
# A switch as text. defaults write leaves it if it isn't given a type, and some apps do too
SWITCH = {"yes", "no", "true", "false"}


@dataclass(frozen=True)
class LeftOut:
    """A setting that isn't saved. Both can be shown and logged."""

    name: str  # NO_NAME if it may be private itself, such as one with an e-mail address in it. Or NOT_SHOWN
    reason: str


def left_out(name: str, value: object) -> LeftOut | None:
    """Why a stored value isn't saved, or None if it counts as chosen. If a value holds others, and one of them would be
    left out, all of it is: the app may not work with half of it."""
    if name in CHOSEN:
        return None
    if not name.strip() or not name.isprintable():  # nobody could name it in skip, or see in a list what it is
        return LeftOut(NOT_SHOWN, STATE)
    parts = list(_parts(name, value))
    if _tells(name):
        return LeftOut(NO_NAME, PRIVATE)
    if any(_is_private(*part) for part in parts):
        return LeftOut(name, PRIVATE)
    if any(_is_state(*part) for part in parts):
        return LeftOut(name, STATE)
    return None


def _parts(name: str, value: object) -> Iterator[tuple[str, object]]:
    """A value and all that is in it, each with its name. What is in a list has the name of the list. Many apps keep a
    dictionary or a list as JSON, in a text."""
    if isinstance(value, str) and value.lstrip().startswith(("{", "[")):
        with suppress(ValueError):
            value = json.loads(value)
    yield name, value
    if isinstance(value, dict):
        for key, part in value.items():
            yield from _parts(str(key), part)
    elif isinstance(value, list):
        for part in value:
            yield from _parts(name, part)


def _is_private(name: str, value: object) -> bool:
    words = _words(name)
    return (
        # Nothing can look into binary data, or into a type that isn't known here
        not isinstance(value, str | int | float | datetime | dict | list | None)
        or _tells(name)
        or (isinstance(value, str) and _tells(value))
        or SECRET_NAME.search(words) is not None
        or (WHICH_ONE.search(words) is not None and not _is_switch(value))
        or (KEY.search(words) is not None and isinstance(value, str) and len(value) >= KEYBOARD_KEY)
    )


def _is_state(name: str, value: object) -> bool:
    words = _words(name)
    return (
        _is_moment(value)
        # No number at all, and never equal to itself, so each save would find a change
        or (isinstance(value, float) and math.isnan(value))
        or FRAMEWORK.match(name) is not None
        or HAPPENED.search(words) is not None
        or (MEASURED.search(words) is not None and not _is_switch(value))
    )


def _is_moment(value: object) -> bool:
    """Nobody chooses a moment. An app notes when it did something."""
    first, last = MOMENT
    is_seconds = isinstance(value, float) and first < value < last and not value.is_integer()
    return isinstance(value, datetime) or is_seconds


def _is_switch(value: object) -> bool:
    return isinstance(value, bool) or (isinstance(value, str) and value.lower() in SWITCH)


def _words(text: str) -> str:
    return "-".join(WORD.findall(text)).lower()


def _tells(text: str) -> bool:
    """Whether a name or a text has something private in it, whatever it is for."""
    return bool(ADDRESS.search(text) or SECRET_IN_TEXT.search(_words(text)) or any(map(_is_random, _runs(text))))


def _runs(text: str) -> Iterator[str]:
    """The long runs in a text, as a whole and between each /. A path or a URL can have a key as one of its parts."""
    for run in RUN.findall(text):
        yield run
        yield from (part for part in run.split("/") if len(part) >= LONG)


def _is_random(run: str) -> bool:
    """Whether a run is random and not made of words, as names and paths are. How many different characters it has
    doesn't tell: long names have more of them than a key in hexadecimal."""
    pieces = PIECE.findall(run)
    if not pieces:
        return False
    shortest, longest = PIECES
    average = sum(map(len, pieces)) / len(pieces)
    return not shortest <= average <= longest or len(CHANGE.findall(run)) >= CHANGES
