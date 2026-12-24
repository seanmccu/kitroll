"""The settings repo's URL: whether kitroll takes it, and whether the repo behind it is private. No message quotes a URL
as it was given, since it may hold a secret."""

import logging
import re
import time
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen

from kitroll.settings import has_credentials

TIMEOUT_SECONDS = 20
# What a git server answers with, and only if it lets the one asking read the repo
READABLE = "application/x-git-upload-pack-advertisement"
# SSH's short form, user@host:path, which urlsplit doesn't know. One letter before the colon is a Windows drive, and two
# colons name one of git's helpers, such as ext::
SHORT_FORM = re.compile(r"(?:[^\s/\\:@]+@)?([^\s/\\:@]{2,}):(?!:)([^?#]+)")

_log = logging.getLogger(__name__)


def url_problem(url: str) -> str | None:
    """Why kitroll doesn't take this URL for a settings repo, or None if it does."""
    if has_credentials(url):
        return "the URL has a user name, password or token in it: take it out, and let git sign in as it usually does"
    if _web_address(url) is None:
        return "the settings repo's URL has to be an HTTPS or SSH one"
    return None


def why_not_private(url: str) -> str | None:
    """None if the repo is private. Otherwise what is wrong: anyone can read it, or there is no telling.

    It asks the way a stranger's git would, with no sign-in. Only an answer of 401, "sign in first", counts as private.
    A repo that isn't there gets that answer too, but then git can't clone or push to it either."""
    address = _web_address(url)
    if address is None:
        return "kitroll can't tell whether the settings repo is private: its URL isn't an HTTPS or SSH one"
    place = f"{address}/info/refs"
    request = Request(f"{place}?service=git-upload-pack", headers={"User-Agent": "git/2 (kitroll)"})
    started, result = time.monotonic(), "no answer"
    try:
        with urlopen(request, timeout=TIMEOUT_SECONDS) as answer:
            result = f"HTTP {answer.status}"
            if answer.headers.get_content_type() == READABLE:
                return f"{address} is public: anyone could read this Mac's settings. Make it private first"
            reason = "it answered with something other than a git repo"
    except HTTPError as e:
        result = f"HTTP {e.code}"
        if e.code == 401:
            return None
        reason = f"it answered with HTTP {e.code}"
    except (OSError, HTTPException, ValueError) as e:
        reason = str(e)
    finally:
        _log.debug(f"GET {place}: {result} after {time.monotonic() - started:.1f} s")
    return f"kitroll can't tell whether the settings repo is private, so it won't use it. It asked {address}: {reason}"


def _web_address(url: str) -> str | None:
    """The repo's HTTPS address, for an HTTPS or SSH URL, without a user name. None for any other URL."""
    if re.search(r"[\x00-\x20\x7f]", url):
        return None
    if "://" in url:
        try:
            parts = urlsplit(url)
            host, port = parts.hostname, parts.port
        except ValueError:
            return None
        if parts.scheme not in ("https", "ssh") or parts.query or parts.fragment:
            return None
        path = parts.path
        if host and ":" in host:
            host = f"[{host}]"
        if port and parts.scheme == "https":  # an SSH port says nothing about the HTTPS one
            host = f"{host}:{port}"
    elif short := SHORT_FORM.fullmatch(url):
        host, path = short.groups()
    else:
        return None
    path = path.strip("/")
    return f"https://{host}/{quote(path, safe='/~%')}" if host and path else None
