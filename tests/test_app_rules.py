"""The rules for what of an app isn't saved. All names and values are made up, and so are the keys: they are made here,
since a scan for secrets would find them in this file."""

import json
import uuid
from base64 import b32encode, b64encode
from datetime import datetime
from hashlib import sha256
from itertools import count

import pytest

from kitroll.app_rules import NO_NAME, NOT_SHOWN, PRIVATE, STATE, LeftOut, left_out

HEX = sha256(b"made up").hexdigest()
ID = str(uuid.uuid5(uuid.NAMESPACE_DNS, "example.com")).upper()
LICENSE = "-".join(HEX[i : i + 5].upper() for i in range(0, 25, 5))
LETTERS = "".join(filter(str.isalpha, b64encode(sha256(b"made up").digest()).decode()))[:24]
ONE_CASE = b32encode(sha256(b"a").digest()).decode()[:24]


def base64(start: str, *, longest: int) -> str:
    """A key of 32 characters with a / in it, that starts with this and has no longer part between two of them."""
    keys = (b64encode(sha256(b"%d" % number).digest()).decode()[:32] for number in count())
    return next(key for key in keys if key.startswith(start) and "/" in key and max(map(len, key.split("/"))) < longest)


def reason(name: str, value: object) -> str | None:
    """Why it is left out. Its name has to be there: that is what a log shows of a wrong rule."""
    why = left_out(name, value)
    assert why is None or why.name == name
    return why.reason if why else None


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("showMenuBarIcon", True),
        ("startAtLogin", True),
        ("theme", "dark"),
        ("greeting", ""),
        ("fontSize", 13),
        ("opacity", 0.85),
        ("toolbar", ["open", "save"]),
        ("colors", {"text": "#202020", "back": "#FFFFFF"}),
        ("margins", "[4, 8]"),
        ("pattern", "[a-z]+ {2}"),
        # With a word from a rule in it, or a part of one
        ("frameRate", 60),
        ("dateFormat", "d MMMM yyyy"),
        ("cacheSize", 512),
        ("discountInPercent", 10),
        ("showsAuthor", "always"),
        ("userIdleMinutes", 5),
        ("compassWidth", 40),
        ("compass", "always"),
        ("bypass", "never"),
        ("passThrough", "always"),
        ("unlockSound", "Ping"),
        ("registeredShortcuts", 3),
        ("supportsTabs", "always"),
        ("appleMusicVolume", 3),
        ("firstUserColumn", 2),
        ("dividerWidth", 2),
        ("numberFormat", "0.00"),
    ],
)
def test_what_somebody_chose_is_kept(name: str, value: object) -> None:
    assert reason(name, value) is None


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("NSUserKeyEquivalents", {"Show Password": "@~p", "\x1bWindow\x1bRecent Files": "~/"}),
        ("AppleLanguages", ["de-DE", "en-US"]),
    ],
)
def test_what_somebody_chose_for_one_app_in_system_settings_is_kept(name: str, value: object) -> None:
    assert reason(name, value) is None


# The app's own state


@pytest.mark.parametrize(
    "name",
    [
        "NSNavPanelExpandedStateForSaveMode",
        "SUEnableAutomaticChecks",
        "AppleTextDirection",
        "com.apple.example.enabled",
        "WebKitExample",
        "SquirrelMacExample",
        "didCheckScreen",
        "wasVisible",
        "alreadyThere",
        "welcomeShown",
        "ViewerIntroShown",
        "introStep",
        "hasSeenTips",
        "tipDismissed",
        "hasLaunchedBefore",
        "askedForHelp",
        "promptedForRating",
        "agreedToTerms",
        "termsAccepted",
        "migratedToNewFormat",
        "settingsMigration",
        "onboardingStep",
        "firstRun",
        "isFirstLaunch",
        "first_start",
        "firstUse",
        "firstlaunch",
        "hasBeenOpened",
        "hasCompletedSetup",
        "hasFinishedSetup",
        "hasRun",
        "lastCheckWorked",
        "lastupdated",
        "updateFound",
        "updatesAvailable",
    ],
)
@pytest.mark.parametrize("value", [True, 2])
def test_what_an_app_did_or_showed_is_state_also_as_a_switch(name: str, value: object) -> None:
    assert reason(name, value) == STATE


MEASURED = [
    "mainWindow",
    "reopenWindows",
    "tabSelected",
    "sheetFrame",
    "splitFrames",
    "columnWidth",
    "sidebarWidths",
    "installDate",
    "openDates",
    "timestamp",
    "syncTimeStamp",
    "reopenLastFile",
    "recentFiles",
    "showRecents",
    "cachedFeeds",
    "feedCache",
    "clearCaches",
    "launchCount",
    "tagCounter",
    "itemCounts",
    "numberOfStarts",
    "totalNumberOfStarts",
    "highWater",
    "appVersion",
    "appBuild",
    "buildNumber",
    "sendAnalytics",
    "telemetry",
    "usageData",
    "statistics",
]


@pytest.mark.parametrize("name", MEASURED)
@pytest.mark.parametrize("value", [3, "40 40 800 600", [1, 2]])
def test_a_position_a_date_or_a_counter_is_state(name: str, value: object) -> None:
    assert reason(name, value) == STATE


@pytest.mark.parametrize("name", MEASURED)
@pytest.mark.parametrize("value", [True, False, "YES", "false"])
def test_a_switch_is_no_position_date_or_counter(name: str, value: object) -> None:
    assert reason(name, value) is None


@pytest.mark.parametrize("value", [datetime(2026, 12, 24), 788_000_000.25, 1_790_000_000.5])
def test_a_moment_is_state_whatever_its_name(value: object) -> None:
    assert reason("added", value) == STATE


@pytest.mark.parametrize("value", [1_073_741_824, 1_073_741_824.0, 0.5, 4e9 + 0.5])
def test_a_large_number_is_no_moment(value: object) -> None:
    assert reason("largestFile", value) is None


# What may be private


@pytest.mark.parametrize(
    "name",
    [
        "accessToken",
        "clientSecret",
        "password",
        "savedPassWord",
        "passcode",
        "pass_phrase",
        "passKey",
        "passwd",
        "ftpPwd",
        "pass",
        "proxyPass",
        "smtp_pass",
        "credentials",
        "cookies",
        "authCode",
        "OAuthState",
        "authorized",
        "apiKey",
        "API_KEY",
        "licenseName",
        "LICENCE",
        "isLicensed",
        "serial",
        "registrationName",
        "purchases",
        "receiptData",
        "activationCode",
        "unlockCode",
        "regCode",
        "registeredTo",
        "registeredname",
        "Paddle-Viewer",
        "currentAccount",
        "email",
        "eMail",
        "phoneNumber",
        "fullName",
        "userName",
        "username",
        "user_id",
        "userInfo",
        "currentUser",
    ],
)
@pytest.mark.parametrize("value", ["", "Mia", 7, True])
def test_a_name_with_a_word_for_a_secret_is_private_whatever_the_value(name: str, value: object) -> None:
    assert reason(name, value) == PRIVATE


WHICH_ONE = [
    "colorProfile",
    "privateBrowsing",
    "restoreSession",
    "identifier",
    "deviceUUID",
    "showGUID",
    "latitude",
    "homeLongitude",
    "deviceID",
    "machine_id",
    "hardwareId",
    "clientId",
    "installId",
    "installationId",
    "anonymousId",
    "distinct_id",
    "trackingId",
]


@pytest.mark.parametrize("name", WHICH_ONE)
def test_what_says_which_person_or_mac_it_is_is_private_but_a_switch_is_not(name: str) -> None:
    assert [reason(name, value) for value in ("Mia", 7, {"on": True})] == [PRIVATE] * 3
    assert [reason(name, value) for value in (True, False, "yes")] == [None] * 3


@pytest.mark.parametrize(
    ("name", "value", "why"),
    [
        ("key", "ABCD-1234-X", PRIVATE),
        ("signingKeys", ["ABCD-1234-X"], PRIVATE),
        ("toggleKey", "F12", None),
        ("toggleKey", "backspace", None),
        ("toggleKey", 49, None),
        ("keyboardLayout", "International", None),
    ],
)
def test_a_key_is_private_unless_it_can_be_one_on_the_keyboard(name: str, value: object, why: str | None) -> None:
    assert reason(name, value) == why


@pytest.mark.parametrize("value", [b"", b"bplist00", (1, 2)])
def test_what_nothing_can_look_into_is_private(value: object) -> None:
    assert reason("toolbar", value) == PRIVATE


@pytest.mark.parametrize(
    "value",
    [
        "mia@example.com",
        "Mia <mia.b+news@mail.example.com>",
        "https://example.com/?for=mia%40example.com",
        "https://mia:1234@example.com/feed",
        "ssh://mia@server",
    ],
)
def test_an_address_of_a_person_is_private(value: str) -> None:
    assert reason("feed", value) == PRIVATE


@pytest.mark.parametrize(
    "value",
    [
        "https://example.com/feed?token=1234",
        "https://example.com/feed?v=2&api_key=1234",
        "Authorization: Basic 1234",
        "PASSWORD=1234 sync --all",
        "https://example.com/feed?user=mia&pass=1234",
        "Activation code: 1234",
        "secretKey : 1234",
        '<a "password": "1234">',
    ],
)
def test_a_text_that_gives_a_secret_is_private(value: str) -> None:
    assert reason("command", value) == PRIVATE


@pytest.mark.parametrize(
    "value",
    [
        "https://example.com/account/feed?page=2",
        "https://example.com:8080/a@b",
        "Forgot your password?",
        "All tests pass",
        "@mia",
        "com.example.password-manager",
    ],
)
def test_a_text_that_only_has_such_a_word_is_kept(value: str) -> None:
    assert reason("command", value) is None


@pytest.mark.parametrize(
    "value",
    [
        HEX,
        HEX[:20],
        ID,
        LICENSE,
        HEX.translate(str.maketrans("0123456789", "ghijklmnop")),
        LETTERS,
        ONE_CASE,
        base64("", longest=20),
        base64("/", longest=32),
        f"Bearer {HEX}",
        f"/Users/mia/Library/Example/{HEX}/data",
        f"https://example.com/downloads/viewer/pictures/holiday/{LETTERS}",
    ],
    ids=[
        "hex",
        "short",
        "uuid",
        "license",
        "lower case",
        "letters",
        "one case and digits",
        "base64",
        "base64 like a path",
        "in a text",
        "in a path",
        "in a url",
    ],
)
def test_long_random_text_is_private_wherever_it_is(value: str) -> None:
    assert reason("theme", value) == PRIVATE


@pytest.mark.parametrize(
    "value",
    [
        "/Users/mia/Library/Application Support/Example Viewer/Themes/Dark.theme",
        "~/Documents/2026/Holiday/Pictures/Best",
        "file:///System/Library/ColorSync/Example.icc",
        "https://www.example.com/downloads/viewer/latest/index.html",
        "America/Argentina/Buenos_Aires",
        "com.example.SomeCompanyWithALongName.ViewerForPictures",
        "aVeryLongNameOfSomethingThatAnAppCanDo",
        "convertMp3FilesToMp4WithBestQuality",
        "cmd+shift+option+control+k",
        "2026-12-24T15:52:00+01:00",
        "------------------------",
        HEX[:19],
    ],
)
def test_long_text_made_of_words_is_kept(value: str) -> None:
    assert reason("theme", value) is None


# A value that holds others


@pytest.mark.parametrize(
    ("inside", "why"),
    [
        ({"size": 3, "token": "1234"}, PRIVATE),
        ({"size": 3, "address": "mia@example.com"}, PRIVATE),
        ({"mia@example.com": 3}, PRIVATE),
        ({"size": 3, "deeper": [{"icon": b"\x89"}]}, PRIVATE),
        (["dark", HEX], PRIVATE),
        ({"size": 3, "lastOpened": 7}, STATE),
        ([{"added": datetime(2026, 12, 24)}], STATE),
        ({"lastOpened": 7, "token": "1234"}, PRIVATE),
        ({"size": 3, "deeper": [{"showWindow": True}, "dark"]}, None),
        ([], None),
        ({}, None),
        ({"size": None}, None),
    ],
)
def test_a_value_is_left_out_as_a_whole_if_anything_in_it_would_be(inside: object, why: str | None) -> None:
    assert reason("layout", inside) == why


@pytest.mark.parametrize(
    ("inside", "why"),
    [
        ({"size": 3, "token": 1234}, PRIVATE),
        ([{"lastOpened": 7}], STATE),
        ({"size": 3, "showWindow": True}, None),
        ({"more": json.dumps({"token": 1234})}, PRIVATE),
    ],
)
def test_json_in_a_text_is_a_value_that_holds_others(inside: object, why: str | None) -> None:
    assert reason("layout", json.dumps(inside)) == why
    assert reason("layout", "\n " + json.dumps(inside, indent=2)) == why


@pytest.mark.parametrize("value", [float("nan"), [1.5, float("nan")], {"size": float("nan")}])
def test_what_is_never_equal_to_itself_is_state(value: object) -> None:
    """Or each save would find a change."""
    assert reason("size", value) == STATE
    assert reason("size", float("inf")) is None


# A name that is private itself, or none


@pytest.mark.parametrize("name", ["inbox mia@example.com", f"feed-{HEX}", ID, "ssh://mia@server", "token:1234"])
def test_a_private_name_isnt_given_back(name: str) -> None:
    assert left_out(name, True) == LeftOut(NO_NAME, PRIVATE)
    assert name not in repr(left_out(name, True))


def test_a_long_name_isnt_a_private_one() -> None:
    assert left_out("showTheNameOfEachColumnInTheListOfPictures@Display:12", True) is None


@pytest.mark.parametrize("name", ["", " ", "theme\nsize", "\x1b[2Jtheme"])
def test_a_name_that_cant_be_shown_isnt_given_back(name: str) -> None:
    """One app has a setting with an empty name. Nobody could leave that out with skip."""
    assert left_out(name, True) == LeftOut(NOT_SHOWN, STATE)
